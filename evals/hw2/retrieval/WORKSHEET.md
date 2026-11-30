# Перегляд пошукових питань HW2

Усі 12 еталонів запропоновані й очікують ручного перегляду. Це development-набір.
Для кожного питання перевірте цитати в оригінальному PDF або HTML, scope та достатність усіх фактів.
Кожна група required_evidence потрібна для відповіді. Усередині групи достатньо одного alternative_chunk_id.
Фрагменти close_distractors допомагають перевірити близькі помилки. Їхні чанки можуть також містити правильний факт.
У reviews.json змініть status на approved або rejected, заповніть reviewer і reviewed_on у форматі YYYY-MM-DD.
У notes зазначте виправлення. label_sha256 зберігає зв’язок зі змістом переглянутого питання.
Після перевірки виконайте uv run --project hw2 --locked python -m hw2.retrieval_review validate --require-approved.

## dev01

У нотатці Nell Vey до Murder in Redwater що означають квадрат і коло біля запису в поромному журналі?

Scope — {"document_id": "dm_redwater_nell_vey", "version": "1.0"}

Факт 1 — Nell Vey, the Ferry Tally Clerk | Murder in Redwater · The second-bell crossing · HTML #second-bell-crossing
Джерело — data/hw2/html/redwater-nell-vey.html, offsets [919, 996).

> The square beside the ledger entry means freight; a circle marks a passenger.

Альтернативні чанки — chunk_c347c9b872119b746e2e133b

Близький відволікальний фрагмент

> The two copper pieces paid for the satchel’s passage.

## dev02

У сцені Nell Vey що вона перевозила другого дзвону і хто ще був у човні?

Scope — {"document_id": "dm_redwater_nell_vey", "version": "1.0"}

Факт 1 — Nell Vey, the Ferry Tally Clerk | Murder in Redwater · The second-bell crossing · HTML #second-bell-crossing
Джерело — data/hw2/html/redwater-nell-vey.html, offsets [774, 885).

> On the night Marcus Redwood died, Nell rowed a red canvas medicine satchel across the river at the second bell.

Альтернативні чанки — chunk_c347c9b872119b746e2e133b

Факт 2 — Nell Vey, the Ferry Tally Clerk | Murder in Redwater · The second-bell crossing · HTML #second-bell-crossing
Джерело — data/hw2/html/redwater-nell-vey.html, offsets [886, 918).

> Nell was the only person aboard.

Альтернативні чанки — chunk_c347c9b872119b746e2e133b

Близький відволікальний фрагмент

> a cooper mentions seeing a late fare in the ferry ledger on the night Marcus Redwood died. He saw the entry, not the boat.

## dev03

Де захована duplicate freight receipt біля west landing і чи вказані на ній відправник та одержувач?

Scope — {}

Факт 1 — Nell Vey, the Ferry Tally Clerk | Murder in Redwater · The duplicate behind the blue tide board · HTML #duplicate-receipt
Джерело — data/hw2/html/redwater-nell-vey.html, offsets [1642, 1729).

> The duplicate freight receipt is tucked behind the blue tide board at the west landing.

Альтернативні чанки — chunk_0a9433f232428b5da94f68d9

Факт 2 — Nell Vey, the Ferry Tally Clerk | Murder in Redwater · The duplicate behind the blue tide board · HTML #duplicate-receipt
Джерело — data/hw2/html/redwater-nell-vey.html, offsets [1813, 1857).

> There is no sender or recipient on the slip.

Альтернативні чанки — chunk_0a9433f232428b5da94f68d9

Близький відволікальний фрагмент

> The next line names the neighbor who needed the medicine.

## dev04

У сцені Nell Vey за якої обіцянки вона показує журнал і як реагує на погрозу прочитати його всій набережній?

Scope — {"document_id": "dm_redwater_nell_vey", "version": "1.0"}

Факт 1 — Nell Vey, the Ferry Tally Clerk | Murder in Redwater · What Nell will say aloud · HTML #earning-nells-trust
Джерело — data/hw2/html/redwater-nell-vey.html, offsets [1356, 1437).

> If the party promises to copy only the cargo entry, Nell turns the ledger around.

Альтернативні чанки — chunk_1228c01f55eba88ed3110d58

Факт 2 — Nell Vey, the Ferry Tally Clerk | Murder in Redwater · What Nell will say aloud · HTML #earning-nells-trust
Джерело — data/hw2/html/redwater-nell-vey.html, offsets [1438, 1506).

> If they threaten to read it to the whole quay, she shuts the window.

Альтернативні чанки — chunk_1228c01f55eba88ed3110d58

Близький відволікальний фрагмент

> Let the cooper point them to the public freight slips; the inquiry can continue either way.

## dev05

У The Borrowed Echo Booth яка ознака допомагає визначити банку з Amber thread, і який звук вона містить?

Scope — {"document_id": "dm_witchlight_borrowed_echo_booth", "version": "1.0"}

Факт 1 — The Borrowed Echo Booth | Witchlight Beer Festival · The three echo jars · HTML #three-echo-jars
Джерело — data/hw2/html/witchlight-borrowed-echo-booth.html, offsets [1485, 1673).

> Thread on the lid = Amber thread | What a player can observe = A grain of sugar rolls toward this jar even on a level shelf. | Sound inside (DM only) = Letha’s laugh, saved for Orris Reed.

Альтернативні чанки — chunk_28ae401fb5ad7000e1d8aac1

Близький відволікальний фрагмент

> Thread on the lid = Grey thread | What a player can observe = A tin spoon taps this jar twice when laid beside it. | Sound inside (DM only) = The last market bell.

## dev06

У The Borrowed Echo Booth що має зробити Orris для приватного прослуховування сміху і хто почує звук, якщо відкрити банку без стаканчика?

Scope — {"document_id": "dm_witchlight_borrowed_echo_booth", "version": "1.0"}

Факт 1 — The Borrowed Echo Booth | Witchlight Beer Festival · Playback for one listener · HTML #private-playback
Джерело — data/hw2/html/witchlight-borrowed-echo-booth.html, offsets [1867, 1985).

> To hear Letha’s laugh privately, Orris holds an empty paper cup under the amber-thread jar while Vesper lifts its lid.

Альтернативні чанки — chunk_ffcc4d0fcfa26674ce1092bc

Факт 2 — The Borrowed Echo Booth | Witchlight Beer Festival · Playback for one listener · HTML #private-playback
Джерело — data/hw2/html/witchlight-borrowed-echo-booth.html, offsets [2096, 2150).

> Without a cup, an opened jar plays to the whole queue.

Альтернативні чанки — chunk_ffcc4d0fcfa26674ce1092bc

Близький відволікальний фрагмент

> The queue hears only the seal pop.

## dev07

Як Vesper Thimble вчиняє з нерозв’язаною загадкою банок після третього передзвону і яке місце в черзі отримує Orris завтра?

Scope — {}

Факт 1 — The Borrowed Echo Booth | Witchlight Beer Festival · The closing chime · HTML #closing-chime
Джерело — data/hw2/html/witchlight-borrowed-echo-booth.html, offsets [2213, 2261).

> At the third chime, Vesper ties down the awning.

Альтернативні чанки — chunk_968beee930a881465c520af7

Факт 2 — The Borrowed Echo Booth | Witchlight Beer Festival · The closing chime · HTML #closing-chime
Джерело — data/hw2/html/witchlight-borrowed-echo-booth.html, offsets [2262, 2369).

> If the puzzle is still open, she keeps the jars sealed overnight and puts Orris first in line for tomorrow.

Альтернативні чанки — chunk_968beee930a881465c520af7

Близький відволікальний фрагмент

> If he heard the laugh, he sends the party away with warm sugared pears.

## dev08

У The Borrowed Echo Booth що відбувається з ложкою біля Grey thread і який звук зберігає ця банка?

Scope — {"document_id": "dm_witchlight_borrowed_echo_booth", "version": "1.0"}

Факт 1 — The Borrowed Echo Booth | Witchlight Beer Festival · The three echo jars · HTML #three-echo-jars
Джерело — data/hw2/html/witchlight-borrowed-echo-booth.html, offsets [1675, 1838).

> Thread on the lid = Grey thread | What a player can observe = A tin spoon taps this jar twice when laid beside it. | Sound inside (DM only) = The last market bell.

Альтернативні чанки — chunk_28ae401fb5ad7000e1d8aac1

Близький відволікальний фрагмент

> Thread on the lid = Amber thread | What a player can observe = A grain of sugar rolls toward this jar even on a level shelf. | Sound inside (DM only) = Letha’s laugh, saved for Orris Reed.

## dev09

У At the Hour of Death як відчинити прохід через twin mirrors і хто знає цей спосіб?

Scope — {"document_id": "trilemma_55", "version": "1.0"}

Факт 1 — At the Hour of Death · THE TWIN MIRRORS · PDF [2]
Джерело — data/hw2/downloads/trilemma_55.pdf, offsets [4853, 4948).

> Anyone who says, “Let me pass,” or similar can walk through the mirror, emerging from its twin.

Альтернативні чанки — chunk_b9d9ca3e5f52a711bce1fc49

Факт 2 — At the Hour of Death · THE TWIN MIRRORS · PDF [2]
Джерело — data/hw2/downloads/trilemma_55.pdf, offsets [4949, 4996).

> Sierk and the Physician know this and use them.

Альтернативні чанки — chunk_b9d9ca3e5f52a711bce1fc49

Близький відволікальний фрагмент

> If anyone ever rests near a mirror, Sierk carves a new piece for them, then sneaks to the study to place it.

## dev10

У At the Hour of Death які фігурки відповідають Physician і spider та на яких секторах вони стоять спочатку?

Scope — {"document_id": "trilemma_55", "version": "1.0"}

Факт 1 — At the Hour of Death · THE OPENING ARRANGEMENT · PDF [2]
Джерело — data/hw2/downloads/trilemma_55.pdf, offsets [6694, 6756).

> A wooden beetle on wedge III (the physician in the bedchamber)

Альтернативні чанки — chunk_391403723c14f5108a7269b6

Факт 2 — At the Hour of Death · THE OPENING ARRANGEMENT · PDF [2]
Джерело — data/hw2/downloads/trilemma_55.pdf, offsets [6824, 6891).

> A clear glass spider on wedge IV (the spider in the fallen stables)

Альтернативні чанки — chunk_391403723c14f5108a7269b6

Близький відволікальний фрагмент

> An ivory phalanx on outer F (the skeletal phalanx on patrol)

## dev11

Яке свідчення про ancient Martoi потрібне Agya of the Jyx?

Scope — {}

Факт 1 — The Raindrinkers · AGYA OF THE JYX · PDF [1]
Джерело — data/hw2/downloads/trilemma_49.pdf, offsets [3859, 3924).

> Needs: Evidence of the ancient Martoi and their poisonous weapons

Альтернативні чанки — chunk_b1074706d65a1a2a1074e392

Близький відволікальний фрагмент

> Needs: Another safe source of water

## dev12

До якого народу за замовчуванням належать прийняті до Raindrinkers чужинці?

Scope — {}

Факт 1 — The Raindrinkers · THE HENDRI · PDF [2]
Джерело — data/hw2/downloads/trilemma_49.pdf, offsets [6003, 6072).

> Those who are adopted into the Raindrinkers become Hendri by default.

Альтернативні чанки — chunk_4e3d29df09ad10e24804db06

Близький відволікальний фрагмент

> The Jyx once drank rain for convenience

