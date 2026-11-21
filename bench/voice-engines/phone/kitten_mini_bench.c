/* Phone side of the Kitten TTS 2 Mini speed check.
 *
 * Runs the Mini's ONNX graph on inputs prepared on the Mac (phoneme tokens, style row, speed),
 * with the ONNX Runtime library the Android app already bundles. The model is loaded once, as
 * the app would. Prints one ROW line per chunk with the generation time, and writes each
 * waveform and its durations so the Mac can trim, transcribe and check them.
 *
 *   kitten_mini_bench MODEL.onnx INPUTS.bin OUT_DIR THREADS REPEATS
 *
 * INPUTS.bin: int32 count, then per chunk: int32 sentence, int32 n, int64 tokens[n],
 * float32 style[256], float32 speed.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/resource.h>
#include "onnxruntime_c_api.h"

#define API_VERSION 28 /* the app bundles ONNX Runtime 1.28 */
static const OrtApi *ort;

static void check(OrtStatus *s) {
  if (s) { fprintf(stderr, "ORT error: %s\n", ort->GetErrorMessage(s)); exit(1); }
}

static double now(void) {
  struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec + t.tv_nsec / 1e9;
}

typedef struct { int sentence, n; int64_t *tokens; float style[256]; float speed; } Chunk;

int main(int argc, char **argv) {
  if (argc != 6) { fprintf(stderr, "usage: %s MODEL INPUTS OUT_DIR THREADS REPEATS\n", argv[0]); return 2; }
  int threads = atoi(argv[4]), reps = atoi(argv[5]);
  ort = OrtGetApiBase()->GetApi(API_VERSION);
  if (!ort) { fprintf(stderr, "ONNX Runtime does not offer API %d\n", API_VERSION); return 1; }

  FILE *f = fopen(argv[2], "rb");
  if (!f) { perror(argv[2]); return 1; }
  int count = 0;
  if (fread(&count, 4, 1, f) != 1) return 1;
  Chunk *cs = calloc(count, sizeof(Chunk));
  for (int c = 0; c < count; c++) {
    if (fread(&cs[c].sentence, 4, 1, f) != 1 || fread(&cs[c].n, 4, 1, f) != 1) return 1;
    cs[c].tokens = malloc(sizeof(int64_t) * cs[c].n);
    if (fread(cs[c].tokens, 8, cs[c].n, f) != (size_t)cs[c].n) return 1;
    if (fread(cs[c].style, 4, 256, f) != 256 || fread(&cs[c].speed, 4, 1, f) != 1) return 1;
  }
  fclose(f);

  double t0 = now();
  OrtEnv *env; check(ort->CreateEnv(ORT_LOGGING_LEVEL_WARNING, "kitten", &env));
  OrtSessionOptions *so; check(ort->CreateSessionOptions(&so));
  check(ort->SetIntraOpNumThreads(so, threads));
  check(ort->SetInterOpNumThreads(so, 1));
  check(ort->SetSessionGraphOptimizationLevel(so, ORT_ENABLE_ALL));
  OrtSession *sess; check(ort->CreateSession(env, argv[1], so, &sess));
  double load_s = now() - t0;
  OrtMemoryInfo *mem; check(ort->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &mem));
  printf("BEGIN threads=%d chunks=%d load_s=%.3f\n", threads, count, load_s);

  const char *in_names[] = {"input_ids", "style", "speed"};
  const char *out_names[] = {"waveform", "durations"};
  for (int r = 0; r < reps; r++) {
    for (int c = 0; c < count; c++) {
      Chunk *k = &cs[c];
      int64_t tshape[2] = {1, k->n}, sshape[2] = {1, 256}, pshape[1] = {1};
      OrtValue *in[3] = {0}, *out[2] = {0};
      check(ort->CreateTensorWithDataAsOrtValue(mem, k->tokens, sizeof(int64_t) * k->n, tshape, 2,
                                                ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64, &in[0]));
      check(ort->CreateTensorWithDataAsOrtValue(mem, k->style, sizeof(float) * 256, sshape, 2,
                                                ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &in[1]));
      check(ort->CreateTensorWithDataAsOrtValue(mem, &k->speed, sizeof(float), pshape, 1,
                                                ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &in[2]));
      double a = now();
      check(ort->Run(sess, NULL, in_names, (const OrtValue *const *)in, 3, out_names, 2, out));
      double gen = now() - a;

      size_t ns = 0, nd = 0;
      OrtTensorTypeAndShapeInfo *info;
      check(ort->GetTensorTypeAndShape(out[0], &info)); check(ort->GetTensorShapeElementCount(info, &ns));
      ort->ReleaseTensorTypeAndShapeInfo(info);
      check(ort->GetTensorTypeAndShape(out[1], &info)); check(ort->GetTensorShapeElementCount(info, &nd));
      ort->ReleaseTensorTypeAndShapeInfo(info);
      float *wav; int64_t *dur;
      check(ort->GetTensorMutableData(out[0], (void **)&wav));
      check(ort->GetTensorMutableData(out[1], (void **)&dur));
      if (r == 0) {
        char path[512];
        snprintf(path, sizeof path, "%s/%02d-%02d.f32", argv[3], k->sentence, c);
        FILE *w = fopen(path, "wb"); fwrite(wav, 4, ns, w); fclose(w);
        snprintf(path, sizeof path, "%s/%02d-%02d.dur", argv[3], k->sentence, c);
        w = fopen(path, "wb"); fwrite(dur, 8, nd, w); fclose(w);
      }
      printf("ROW rep=%d sentence=%d chunk=%d tokens=%d gen_s=%.4f samples=%zu\n", r, k->sentence, c, k->n, gen, ns);
      fflush(stdout);
      for (int i = 0; i < 3; i++) ort->ReleaseValue(in[i]);
      for (int i = 0; i < 2; i++) ort->ReleaseValue(out[i]);
    }
  }
  struct rusage ru; getrusage(RUSAGE_SELF, &ru);
  printf("END peak_rss_kb=%ld\n", ru.ru_maxrss);
  ort->ReleaseMemoryInfo(mem); ort->ReleaseSession(sess); ort->ReleaseSessionOptions(so); ort->ReleaseEnv(env);
  return 0;
}
