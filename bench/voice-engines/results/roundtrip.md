# Transcription round-trip check

Each sentence was synthesized, transcribed by a speech recogniser (Whisper large-v3-turbo, int8, through sherpa-onnx) and compared with the text. Text was cleaned of quotation marks and turn dashes first.
A take fails when its length is implausible, or when 4 or more words in a row are missing from, or added to, the transcript.
Word error includes the recogniser's own mistakes, so it is a ceiling on the engine's error, not a measure of it.

| Engine | Language | Sentences | Audio (min) | Failed | Failure rate | 95% upper bound | Median word error | Takes with word error ≤ 10% |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pocket-steps5 | en | 300 | 22.7 | 9 | 3.0% | 5.2% | 0.0% | 84% |
| supertonic3-steps5 | en | 300 | 31.1 | 0 | 0.0% | 1.0% | 0.0% | 94% |
| supertonic3-steps5 | fr | 300 | 31.9 | 2 | 0.7% | 2.1% | 7.4% | 61% |

## pocket-steps5, en

Failed takes:

| # | Why | Text | Heard |
| --- | --- | --- | --- |
| 58 | 4 extra words in a row | But you forget, mamma, said Elizabeth, that we shall meet him at the assemblies, and that Mrs. Long has promis | But you forget, Mama, said Elizabeth, that we shall meet him at the assemblies, and that Mrs. Embles, and that |
| 76 | 5 extra words in a row | But if we do not venture, somebody else will; and after all, Mrs. Long and her nieces must stand their chance; | But if we do not venture, somebody else will. And after all, Mrs. Will. And after all, Mrs. Long and her niece |
| 112 | 5 extra words in a row | An invitation to dinner was soon afterwards despatched; and already had Mrs. Bennet planned the courses that w | invitation to dinner was soon afterwards dispatched, and already had Mrs. Batchett, and already had Mrs. Benne |
| 117 | 7 extra words in a row | The girls grieved over such a number of ladies; but were comforted the day before the ball by hearing that, in | The girls grieved over such a number of ladies, but were comforted the day before the ball by hearing that, in |
| 148 | 7 extra words in a row | They returned, therefore, in good spirits to Longbourn, the village where they lived, and of which they were t | they returned, therefore in good spirits to Longbourn, the village where they lived, and of which they were th |
| 155 | 6 extra words in a row | Everybody said how well she looked; and Mr. Bingley thought her quite beautiful, and danced with her twice. | Everybody said how well she looked, and Mr. Buddy said how well she looked. Bingley thought her quite beautifu |
| 270 | 9 extra words in a row | If a woman conceals her affection with the same skill from the object of it, she may lose the opportunity of f | if a woman conceals her affection with the same skill from the object of it, she may lose the opportunity of f |
| 289 | 8 extra words in a row | Had she merely dined with him, she might only have discovered whether he had a good appetite; but you must rem | And had she merely dying with him, she might only have discovered whether he had a good appetite. But you must |
| 294 | 10 extra words in a row | They always continue to grow sufficiently unlike afterwards to have their share of vexation; and it is better  | They always continue to grow sufficiently unlike afterwards to have their share of vexation. And it is better  |

Largest differences among the takes that passed (often the recogniser's own errors):

| # | Word error | Text | Heard |
| --- | --- | --- | --- |
| 243 | 38% | Is not there a little mistake? said Jane. | eyes not their little mistake said jane |
| 167 | 33% | I dare say the lace upon Mrs. Hurst’s gown, , | But I dare say the lace upon Mrs. Herskown. |
| 225 | 33% | By nature inoffensive, friendly, and obliging, his presentation at St. James’s had made him courteous. | by nature inoffensive, friendly, and obliging his presentation at St. 10, at St. Todd. James had made him cour |
| 16 | 29% | Is that his design in settling here? | What eye is that his design in settling here? |
| 64 | 25% | Don’t keep coughing so, Kitty, for heaven’s sake! | Nan's heat keep coughing, so kitty, for heaven's sake. |
| 73 | 25% | I honour your circumspection. | I honor your circumspection. |

## supertonic3-steps5, en

No failed take.

Largest differences among the takes that passed (often the recogniser's own errors):

| # | Word error | Text | Heard |
| --- | --- | --- | --- |
| 288 | 40% | Not as you represent it. | Not as you represented. |
| 73 | 25% | I honour your circumspection. | I honor your circumspection. |
| 5 | 20% | Mr. Bennet made no answer. | Mr. Bennett made no answer. |
| 103 | 20% | Her report was highly favourable. | Her report was highly favorable. |
| 163 | 18% | O that he had sprained his ancle in the first dance! | Oh, that he had sprained his ankle in the first dance! |
| 149 | 17% | They found Mr. Bennet still up. | They found Mr. Bennett still up. |

## supertonic3-steps5, fr

Failed takes:

| # | Why | Text | Heard |
| --- | --- | --- | --- |
| 171 | 7 words missing in a row | Comment, il n'y a plus de vin! dit en pâlissant à son tour Dantès, regardant alternativement les joues creuses | Dis en palissant azon-azon, tour d'antais, regardant alternativement les joues creuses, éblème du vieillard et |
| 251 | 4 words missing in a row | Patience! dit Danglars, il se presse un peu trop, ce me semble. | Patience, dit danglars, il se pressent putrop, semisambul. |

Largest differences among the takes that passed (often the recogniser's own errors):

| # | Word error | Text | Heard |
| --- | --- | --- | --- |
| 179 | 125% | Oui, balbutia le vieillard. | Ou et Balbucio et Léviéillard. |
| 10 | 100% | Puis, se retournant vers ses hommes: | Pius, c'est le retournant versé comme Homs. |
| 164 | 100% | Patience, patience! ce ne sera rien. | Patients, patients, siniserarien. |
| 69 | 80% | D'excellentes, mon cher monsieur Danglars. | Dixcellence, Monsieur M. Danglars. |
| 158 | 80% | Voyons, conte-moi ton bonheur. | Voyons quantité en bonjour. |
| 248 | 80% | Je le quitte, dit Caderousse. | Jillyquit dit Kaderousse. |
