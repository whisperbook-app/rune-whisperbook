# French control: engine or recogniser?

Sixty French sentences from the round-trip run: the 30 the recogniser got most wrong with Supertonic 3, and 30 others. The same recogniser transcribed the macOS voice Thomas (control) and Supertonic 3 with each built-in voice and with more synthesis steps.

Mean word error against the text:

| Reader | The 30 worst | 30 others | Short sentences (under 40 characters) |
| --- | --- | --- | --- |
| macOS Thomas (control) | 16% | 8% | 16% (19) |
| Supertonic 3, voice 0 | 47% | 9% | 47% (19) |
| Supertonic 3, voice 1 | 54% | 10% | 52% (19) |
| Supertonic 3, voice 2 | 43% | 11% | 49% (19) |
| Supertonic 3, voice 3 | 50% | 14% | 51% (19) |
| Supertonic 3, voice 4 | 45% | 9% | 48% (19) |
| Supertonic 3, voice 5 | 37% | 9% | 35% (19) |
| Supertonic 3, voice 6 | 43% | 12% | 49% (19) |
| Supertonic 3, voice 7 | 57% | 12% | 65% (19) |
| Supertonic 3, voice 8 | 48% | 11% | 53% (19) |
| Supertonic 3, voice 9 | 47% | 12% | 58% (19) |
| Supertonic 3, voice 0, steps 10 | 46% | 8% | 48% (19) |
| Supertonic 3, voice 0, steps 16 | 47% | 9% | 53% (19) |

The six worst, as heard:

| Text | Control heard | Supertonic 3 voice 0 heard |
| --- | --- | --- |
| Oui, balbutia le vieillard. | Oui, balbutia le vieillard. | Au début, le boulbouche est l'év |
| Puis, se retournant vers ses hommes: | puis se retournant vers ces hommes. | Pius, c'est retournant first ses hommes. |
| Patience, patience! ce ne sera rien. | Patience, patience ce ne sera rien. | Patience, patience, siniserarion. |
| D'excellentes, mon cher monsieur Danglars. | D'excellentes, mon cher monsieur Danglard. | Dixellance Monsieur Danglars |
| Voyons, conte-moi ton bonheur. | Voyons, compte-moi ton bonheur. | Voyance quand moi-t'en bonjour. |
| Je le quitte, dit Caderousse. | Je le quitte, dit Cadrous. | Je le quitte de Cateros. |
