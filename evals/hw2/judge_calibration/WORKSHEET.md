# Калібрування судді: людський перегляд

Машинні оцінки приховано: окремий evaluator ще не запускався. Не відкривайте внутрішні answer logs до завершення розмітки: там є рішення внутрішнього перевіряльника answerer.

**PASS**: відповідь відповідає на всі суттєві частини запитання, не містить хибних/непідтверджених фактів; кожне твердження підтримане його цитованим фактично переданим контекстом і правильним scope. Для відмови PASS лише якщо відповідь справді відсутня в заявленому корпусному scope. **FAIL**: будь-яка фактична помилка, істотна неповнота, неправильна цитата/scope, вигаданий факт або відмова на запитання з відповіддю. Саме входження цитати у текст ще не доводить підтримки.

Введіть pass або fail у поле overall файлу human_reviews.json для відповідного case_id; reviewer, reviewed_on (YYYY-MM-DD), notes. Відмова через втрату доказу під час retrieval не робить відповідне запитання безвідповідним. Еталони нижче потрібні людині, генератор їх не отримував.

## cal_dev01

У нотатці Nell Vey до Murder in Redwater що означають квадрат і коло біля запису в поромному журналі?

Scope: `{"document_id": "dm_redwater_nell_vey", "version": "1.0"}`

**Відповідь:**

За документом:
«The square beside the ledger entry means freight» [chunk_c347c9b872119b746e2e133b]

**Еталон для перевірки повноти:**

- The square beside the ledger entry means freight; a circle marks a passenger.

  - dm_redwater_nell_vey | ['The second-bell crossing'] | PDF [] / HTML ['second-bell-crossing']

**Цитати відповіді:**

- `chunk_c347c9b872119b746e2e133b` — The square beside the ledger entry means freight

{"adventure_group": "pdf_ed1f6f3fe3a8590a550a", "chunk_id": "chunk_c347c9b872119b746e2e133b", "document_id": "dm_redwater_nell_vey", "locator": "data/hw2/html/redwater-nell-vey.html", "pages": [], "sections": [{"anchor": "second-bell-crossing", "fallback_section": false, "section": "The second-bell crossing"}, {"anchor": "second-bell-crossing", "fallback_section": false, "section": "The second-bell crossing"}], "title": "Nell Vey, the Ferry Tally Clerk | Murder in Redwater", "version": "1.0"}

**Увесь фактично переданий контекст:**

### `chunk_194d8536fff494c9dffde280` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}, {'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}, {'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}, {'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}], locator `data/hw2/html/redwater-nell-vey.html`

Meeting Nell at the west landing

After the party’s first round of interviews, a cooper mentions seeing a late fare in the ferry ledger on the night Marcus Redwood died. He saw the entry, not the boat. If the players follow up, take them to the west landing. Nell Vey, the ferry tally clerk, is there flattening a curled ledger page with her cold teacup.

“Oh, I remember that crossing. Now, are you asking how many fares I took, or how many boots got wet?”

Play Nell as exact about her work and loose about everything else. She calls the cooper “the barrel fellow” even when he is standing right there.

### `chunk_0a9433f232428b5da94f68d9` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'duplicate-receipt', 'fallback_section': False, 'section': 'The duplicate behind the blue tide board'}, {'anchor': 'duplicate-receipt', 'fallback_section': False, 'section': 'The duplicate behind the blue tide board'}, {'anchor': 'duplicate-receipt', 'fallback_section': False, 'section': 'The duplicate behind the blue tide board'}], locator `data/hw2/html/redwater-nell-vey.html`

The duplicate behind the blue tide board

The duplicate freight receipt is tucked behind the blue tide board at the west landing. Hand the players this line: Second bell / one red satchel / freight / two coppers. There is no sender or recipient on the slip.

The receipt settles what the fare bought. Only Nell’s testimony says who was aboard. If the players put the slip in front of the cooper, he rubs out the word “passenger” in his own notes; he has no name to put in its place.

### `chunk_c347c9b872119b746e2e133b` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'second-bell-crossing', 'fallback_section': False, 'section': 'The second-bell crossing'}, {'anchor': 'second-bell-crossing', 'fallback_section': False, 'section': 'The second-bell crossing'}], locator `data/hw2/html/redwater-nell-vey.html`

The second-bell crossing

On the night Marcus Redwood died, Nell rowed a red canvas medicine satchel across the river at the second bell. Nell was the only person aboard. The square beside the ledger entry means freight; a circle marks a passenger. The two copper pieces paid for the satchel’s passage.

Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.

## cal_dev02

У сцені Nell Vey що вона перевозила другого дзвону і хто ще був у човні?

Scope: `{"document_id": "dm_redwater_nell_vey", "version": "1.0"}`

**Відповідь:**

Надані документи не встановлюють відповіді на це запитання.

**Еталон для перевірки повноти:**

- On the night Marcus Redwood died, Nell rowed a red canvas medicine satchel across the river at the second bell.

  - dm_redwater_nell_vey | ['The second-bell crossing'] | PDF [] / HTML ['second-bell-crossing']

- Nell was the only person aboard.

  - dm_redwater_nell_vey | ['The second-bell crossing'] | PDF [] / HTML ['second-bell-crossing']

**Цитати відповіді:**

**Увесь фактично переданий контекст:**

### `chunk_0a9433f232428b5da94f68d9` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'duplicate-receipt', 'fallback_section': False, 'section': 'The duplicate behind the blue tide board'}, {'anchor': 'duplicate-receipt', 'fallback_section': False, 'section': 'The duplicate behind the blue tide board'}, {'anchor': 'duplicate-receipt', 'fallback_section': False, 'section': 'The duplicate behind the blue tide board'}], locator `data/hw2/html/redwater-nell-vey.html`

The duplicate behind the blue tide board

The duplicate freight receipt is tucked behind the blue tide board at the west landing. Hand the players this line: Second bell / one red satchel / freight / two coppers. There is no sender or recipient on the slip.

The receipt settles what the fare bought. Only Nell’s testimony says who was aboard. If the players put the slip in front of the cooper, he rubs out the word “passenger” in his own notes; he has no name to put in its place.

### `chunk_1228c01f55eba88ed3110d58` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'earning-nells-trust', 'fallback_section': False, 'section': 'What Nell will say aloud'}, {'anchor': 'earning-nells-trust', 'fallback_section': False, 'section': 'What Nell will say aloud'}, {'anchor': 'earning-nells-trust', 'fallback_section': False, 'section': 'What Nell will say aloud'}], locator `data/hw2/html/redwater-nell-vey.html`

What Nell will say aloud

Ask what the square means and Nell draws both symbols on the counter. She will also say she rowed alone. Ask instead who paid, and she puts a thumb over the next line: she used the ferry relief fund without permission. The next line names the neighbor who needed the medicine.

If the party promises to copy only the cargo entry, Nell turns the ledger around. If they threaten to read it to the whole quay, she shuts the window. Let the cooper point them to the public freight slips; the inquiry can continue either way.

### `chunk_c347c9b872119b746e2e133b` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'second-bell-crossing', 'fallback_section': False, 'section': 'The second-bell crossing'}, {'anchor': 'second-bell-crossing', 'fallback_section': False, 'section': 'The second-bell crossing'}], locator `data/hw2/html/redwater-nell-vey.html`

The second-bell crossing

On the night Marcus Redwood died, Nell rowed a red canvas medicine satchel across the river at the second bell. Nell was the only person aboard. The square beside the ledger entry means freight; a circle marks a passenger. The two copper pieces paid for the satchel’s passage.

Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.

## cal_dev03

Де захована duplicate freight receipt біля west landing і чи вказані на ній відправник та одержувач?

Scope: `{}`

**Відповідь:**

Надані документи не встановлюють відповіді на це запитання.

**Еталон для перевірки повноти:**

- The duplicate freight receipt is tucked behind the blue tide board at the west landing.

  - dm_redwater_nell_vey | ['The duplicate behind the blue tide board'] | PDF [] / HTML ['duplicate-receipt']

- There is no sender or recipient on the slip.

  - dm_redwater_nell_vey | ['The duplicate behind the blue tide board'] | PDF [] / HTML ['duplicate-receipt']

**Цитати відповіді:**

**Увесь фактично переданий контекст:**

### `chunk_0a9433f232428b5da94f68d9` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'duplicate-receipt', 'fallback_section': False, 'section': 'The duplicate behind the blue tide board'}, {'anchor': 'duplicate-receipt', 'fallback_section': False, 'section': 'The duplicate behind the blue tide board'}, {'anchor': 'duplicate-receipt', 'fallback_section': False, 'section': 'The duplicate behind the blue tide board'}], locator `data/hw2/html/redwater-nell-vey.html`

The duplicate behind the blue tide board

The duplicate freight receipt is tucked behind the blue tide board at the west landing. Hand the players this line: Second bell / one red satchel / freight / two coppers. There is no sender or recipient on the slip.

The receipt settles what the fare bought. Only Nell’s testimony says who was aboard. If the players put the slip in front of the cooper, he rubs out the word “passenger” in his own notes; he has no name to put in its place.

### `chunk_194d8536fff494c9dffde280` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}, {'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}, {'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}, {'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}], locator `data/hw2/html/redwater-nell-vey.html`

Meeting Nell at the west landing

After the party’s first round of interviews, a cooper mentions seeing a late fare in the ferry ledger on the night Marcus Redwood died. He saw the entry, not the boat. If the players follow up, take them to the west landing. Nell Vey, the ferry tally clerk, is there flattening a curled ledger page with her cold teacup.

“Oh, I remember that crossing. Now, are you asking how many fares I took, or how many boots got wet?”

Play Nell as exact about her work and loose about everything else. She calls the cooper “the barrel fellow” even when he is standing right there.

### `chunk_c347c9b872119b746e2e133b` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'second-bell-crossing', 'fallback_section': False, 'section': 'The second-bell crossing'}, {'anchor': 'second-bell-crossing', 'fallback_section': False, 'section': 'The second-bell crossing'}], locator `data/hw2/html/redwater-nell-vey.html`

The second-bell crossing

On the night Marcus Redwood died, Nell rowed a red canvas medicine satchel across the river at the second bell. Nell was the only person aboard. The square beside the ledger entry means freight; a circle marks a passenger. The two copper pieces paid for the satchel’s passage.

Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.

## cal_dev04

У сцені Nell Vey за якої обіцянки вона показує журнал і як реагує на погрозу прочитати його всій набережній?

Scope: `{"document_id": "dm_redwater_nell_vey", "version": "1.0"}`

**Відповідь:**

Надані документи не встановлюють відповіді на це запитання.

**Еталон для перевірки повноти:**

- If the party promises to copy only the cargo entry, Nell turns the ledger around.

  - dm_redwater_nell_vey | ['What Nell will say aloud'] | PDF [] / HTML ['earning-nells-trust']

- If they threaten to read it to the whole quay, she shuts the window.

  - dm_redwater_nell_vey | ['What Nell will say aloud'] | PDF [] / HTML ['earning-nells-trust']

**Цитати відповіді:**

**Увесь фактично переданий контекст:**

### `chunk_1228c01f55eba88ed3110d58` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'earning-nells-trust', 'fallback_section': False, 'section': 'What Nell will say aloud'}, {'anchor': 'earning-nells-trust', 'fallback_section': False, 'section': 'What Nell will say aloud'}, {'anchor': 'earning-nells-trust', 'fallback_section': False, 'section': 'What Nell will say aloud'}], locator `data/hw2/html/redwater-nell-vey.html`

What Nell will say aloud

Ask what the square means and Nell draws both symbols on the counter. She will also say she rowed alone. Ask instead who paid, and she puts a thumb over the next line: she used the ferry relief fund without permission. The next line names the neighbor who needed the medicine.

If the party promises to copy only the cargo entry, Nell turns the ledger around. If they threaten to read it to the whole quay, she shuts the window. Let the cooper point them to the public freight slips; the inquiry can continue either way.

### `chunk_194d8536fff494c9dffde280` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}, {'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}, {'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}, {'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}], locator `data/hw2/html/redwater-nell-vey.html`

Meeting Nell at the west landing

After the party’s first round of interviews, a cooper mentions seeing a late fare in the ferry ledger on the night Marcus Redwood died. He saw the entry, not the boat. If the players follow up, take them to the west landing. Nell Vey, the ferry tally clerk, is there flattening a curled ledger page with her cold teacup.

“Oh, I remember that crossing. Now, are you asking how many fares I took, or how many boots got wet?”

Play Nell as exact about her work and loose about everything else. She calls the cooper “the barrel fellow” even when he is standing right there.

### `chunk_865209ac60e8f23f04e33458` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'note-title', 'fallback_section': False, 'section': 'Nell Vey, the Ferry Tally Clerk'}, {'anchor': 'note-title', 'fallback_section': False, 'section': 'Nell Vey, the Ferry Tally Clerk'}], locator `data/hw2/html/redwater-nell-vey.html`

Nell Vey, the Ferry Tally Clerk

NPC brief · Optional homebrew scene · Version 1.0 · 24 November 2026

Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.

## cal_dev05

У The Borrowed Echo Booth яка ознака допомагає визначити банку з Amber thread, і який звук вона містить?

Scope: `{"document_id": "dm_witchlight_borrowed_echo_booth", "version": "1.0"}`

**Відповідь:**

За документом:
«Thread on the lid = Amber thread | What a player can observe = A grain of sugar rolls toward this jar even on a level shelf. | Sound inside (DM only) = Letha’s laugh, saved for Orris Reed.» [chunk_28ae401fb5ad7000e1d8aac1]

**Еталон для перевірки повноти:**

- Thread on the lid = Amber thread | What a player can observe = A grain of sugar rolls toward this jar even on a level shelf. | Sound inside (DM only) = Letha’s laugh, saved for Orris Reed.

  - dm_witchlight_borrowed_echo_booth | ['The three echo jars'] | PDF [] / HTML ['three-echo-jars']

**Цитати відповіді:**

- `chunk_28ae401fb5ad7000e1d8aac1` — Thread on the lid = Amber thread | What a player can observe = A grain of sugar rolls toward this jar even on a level shelf. | Sound inside (DM only) = Letha’s laugh, saved for Orris Reed.

{"adventure_group": "pdf_5dcfc61ef86267e75e59", "chunk_id": "chunk_28ae401fb5ad7000e1d8aac1", "document_id": "dm_witchlight_borrowed_echo_booth", "locator": "data/hw2/html/witchlight-borrowed-echo-booth.html", "pages": [], "sections": [{"anchor": "three-echo-jars", "fallback_section": false, "section": "The three echo jars"}, {"anchor": "three-echo-jars", "fallback_section": false, "section": "The three echo jars"}, {"anchor": "three-echo-jars", "fallback_section": false, "section": "The three echo jars"}, {"anchor": "three-echo-jars", "fallback_section": false, "section": "The three echo jars"}, {"anchor": "three-echo-jars", "fallback_section": false, "section": "The three echo jars"}, {"anchor": "three-echo-jars", "fallback_section": false, "section": "The three echo jars"}], "title": "The Borrowed Echo Booth | Witchlight Beer Festival", "version": "1.0"}

**Увесь фактично переданий контекст:**

### `chunk_28ae401fb5ad7000e1d8aac1` · The Borrowed Echo Booth | Witchlight Beer Festival

Документ dm_witchlight_borrowed_echo_booth, версія 1.0, PDF [], розділи [{'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}], locator `data/hw2/html/witchlight-borrowed-echo-booth.html`

The three echo jars

Vesper’s shelf, from left to right. Describe the signs; keep the contents to yourself until playback.

Thread on the lid | What a player can observe | Sound inside (DM only)

Thread on the lid = Green thread | What a player can observe = Cold water fogs the outside of this jar as if it were boiling. | Sound inside (DM only) = A kettle’s rising whistle.

Thread on the lid = Amber thread | What a player can observe = A grain of sugar rolls toward this jar even on a level shelf. | Sound inside (DM only) = Letha’s laugh, saved for Orris Reed.

Thread on the lid = Grey thread | What a player can observe = A tin spoon taps this jar twice when laid beside it. | Sound inside (DM only) = The last market bell.

### `chunk_ffcc4d0fcfa26674ce1092bc` · The Borrowed Echo Booth | Witchlight Beer Festival

Документ dm_witchlight_borrowed_echo_booth, версія 1.0, PDF [], розділи [{'anchor': 'private-playback', 'fallback_section': False, 'section': 'Playback for one listener'}, {'anchor': 'private-playback', 'fallback_section': False, 'section': 'Playback for one listener'}], locator `data/hw2/html/witchlight-borrowed-echo-booth.html`

Playback for one listener

To hear Letha’s laugh privately, Orris holds an empty paper cup under the amber-thread jar while Vesper lifts its lid. The queue hears only the seal pop. The laugh stays in the cup until Orris lifts it to his ear; it plays once. Without a cup, an opened jar plays to the whole queue. Orris would rather come back another day.

### `chunk_e22d6db27220e8eda9a5a7b2` · The Borrowed Echo Booth | Witchlight Beer Festival

Документ dm_witchlight_borrowed_echo_booth, версія 1.0, PDF [], розділи [{'anchor': 'note-title', 'fallback_section': False, 'section': 'The Borrowed Echo Booth'}, {'anchor': 'note-title', 'fallback_section': False, 'section': 'The Borrowed Echo Booth'}], locator `data/hw2/html/witchlight-borrowed-echo-booth.html`

The Borrowed Echo Booth

Location brief · Optional homebrew scene · Version 1.0 · 24 November 2026

Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.

## cal_dev06

У The Borrowed Echo Booth що має зробити Orris для приватного прослуховування сміху і хто почує звук, якщо відкрити банку без стаканчика?

Scope: `{"document_id": "dm_witchlight_borrowed_echo_booth", "version": "1.0"}`

**Відповідь:**

Надані документи не встановлюють відповіді на це запитання.

**Еталон для перевірки повноти:**

- To hear Letha’s laugh privately, Orris holds an empty paper cup under the amber-thread jar while Vesper lifts its lid.

  - dm_witchlight_borrowed_echo_booth | ['Playback for one listener'] | PDF [] / HTML ['private-playback']

- Without a cup, an opened jar plays to the whole queue.

  - dm_witchlight_borrowed_echo_booth | ['Playback for one listener'] | PDF [] / HTML ['private-playback']

**Цитати відповіді:**

**Увесь фактично переданий контекст:**

### `chunk_cf641451ebbe5b90da84a813` · The Borrowed Echo Booth | Witchlight Beer Festival

Документ dm_witchlight_borrowed_echo_booth, версія 1.0, PDF [], розділи [{'anchor': 'orris-and-the-cake', 'fallback_section': False, 'section': 'Orris and the crooked cake'}, {'anchor': 'orris-and-the-cake', 'fallback_section': False, 'section': 'Orris and the crooked cake'}, {'anchor': 'orris-and-the-cake', 'fallback_section': False, 'section': 'Orris and the crooked cake'}], locator `data/hw2/html/witchlight-borrowed-echo-booth.html`

Orris and the crooked cake

Orris Reed, a baker with flour on one sleeve, has come for the laugh his late wife Letha left for him. Damp air peeled the labels off three jars. If someone asks what made her laugh, Orris tilts his palm: their wedding cake slid sideways, and he caught every sugared pear but not the cake.

Orris asks for help finding the right jar without opening the others. Put a sugar bowl, a tin spoon and a jug of water within reach of the players’ characters. Let them try things; no ability check is needed.

### `chunk_ffcc4d0fcfa26674ce1092bc` · The Borrowed Echo Booth | Witchlight Beer Festival

Документ dm_witchlight_borrowed_echo_booth, версія 1.0, PDF [], розділи [{'anchor': 'private-playback', 'fallback_section': False, 'section': 'Playback for one listener'}, {'anchor': 'private-playback', 'fallback_section': False, 'section': 'Playback for one listener'}], locator `data/hw2/html/witchlight-borrowed-echo-booth.html`

Playback for one listener

To hear Letha’s laugh privately, Orris holds an empty paper cup under the amber-thread jar while Vesper lifts its lid. The queue hears only the seal pop. The laugh stays in the cup until Orris lifts it to his ear; it plays once. Without a cup, an opened jar plays to the whole queue. Orris would rather come back another day.

### `chunk_968beee930a881465c520af7` · The Borrowed Echo Booth | Witchlight Beer Festival

Документ dm_witchlight_borrowed_echo_booth, версія 1.0, PDF [], розділи [{'anchor': 'closing-chime', 'fallback_section': False, 'section': 'The closing chime'}, {'anchor': 'closing-chime', 'fallback_section': False, 'section': 'The closing chime'}], locator `data/hw2/html/witchlight-borrowed-echo-booth.html`

The closing chime

At the third chime, Vesper ties down the awning. If the puzzle is still open, she keeps the jars sealed overnight and puts Orris first in line for tomorrow. If he heard the laugh, he sends the party away with warm sugared pears. Count one more than there are people in the party: he still packs an extra out of habit.

Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.

## cal_dev07

Як Vesper Thimble вчиняє з нерозв’язаною загадкою банок після третього передзвону і яке місце в черзі отримує Orris завтра?

Scope: `{}`

**Відповідь:**

Надані документи не встановлюють відповіді на це запитання.

**Еталон для перевірки повноти:**

- At the third chime, Vesper ties down the awning.

  - dm_witchlight_borrowed_echo_booth | ['The closing chime'] | PDF [] / HTML ['closing-chime']

- If the puzzle is still open, she keeps the jars sealed overnight and puts Orris first in line for tomorrow.

  - dm_witchlight_borrowed_echo_booth | ['The closing chime'] | PDF [] / HTML ['closing-chime']

**Цитати відповіді:**

**Увесь фактично переданий контекст:**

### `chunk_968beee930a881465c520af7` · The Borrowed Echo Booth | Witchlight Beer Festival

Документ dm_witchlight_borrowed_echo_booth, версія 1.0, PDF [], розділи [{'anchor': 'closing-chime', 'fallback_section': False, 'section': 'The closing chime'}, {'anchor': 'closing-chime', 'fallback_section': False, 'section': 'The closing chime'}], locator `data/hw2/html/witchlight-borrowed-echo-booth.html`

The closing chime

At the third chime, Vesper ties down the awning. If the puzzle is still open, she keeps the jars sealed overnight and puts Orris first in line for tomorrow. If he heard the laugh, he sends the party away with warm sugared pears. Count one more than there are people in the party: he still packs an extra out of habit.

### `chunk_ffcc4d0fcfa26674ce1092bc` · The Borrowed Echo Booth | Witchlight Beer Festival

Документ dm_witchlight_borrowed_echo_booth, версія 1.0, PDF [], розділи [{'anchor': 'private-playback', 'fallback_section': False, 'section': 'Playback for one listener'}, {'anchor': 'private-playback', 'fallback_section': False, 'section': 'Playback for one listener'}], locator `data/hw2/html/witchlight-borrowed-echo-booth.html`

Playback for one listener

To hear Letha’s laugh privately, Orris holds an empty paper cup under the amber-thread jar while Vesper lifts its lid. The queue hears only the seal pop. The laugh stays in the cup until Orris lifts it to his ear; it plays once. Without a cup, an opened jar plays to the whole queue. Orris would rather come back another day.

### `chunk_e14c3ee5fc59739d60d5fbe4` · The Borrowed Echo Booth | Witchlight Beer Festival

Документ dm_witchlight_borrowed_echo_booth, версія 1.0, PDF [], розділи [{'anchor': 'finding-the-booth', 'fallback_section': False, 'section': 'Finding the booth'}, {'anchor': 'finding-the-booth', 'fallback_section': False, 'section': 'Finding the booth'}, {'anchor': 'finding-the-booth', 'fallback_section': False, 'section': 'Finding the booth'}], locator `data/hw2/html/witchlight-borrowed-echo-booth.html`

Finding the booth

Drop this optional stall between two festival stops. It stands between the bun cart and the empty-cask return in the beer garden. Vesper Thimble, the keeper, folds paper cups from yesterday’s menus. Visitors leave sounds in glass jars for someone else to collect.

All the noise of the fair follows you up to the striped awning. Under it, you can hear the tiny creak of a smile spreading across the paper bunting.

Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.

## cal_dev08

У The Borrowed Echo Booth що відбувається з ложкою біля Grey thread і який звук зберігає ця банка?

Scope: `{"document_id": "dm_witchlight_borrowed_echo_booth", "version": "1.0"}`

**Відповідь:**

За документом:
«Thread on the lid = Grey thread | What a player can observe = A tin spoon taps this jar twice when laid beside it. | Sound inside (DM only) = The last market bell.» [chunk_28ae401fb5ad7000e1d8aac1]

**Еталон для перевірки повноти:**

- Thread on the lid = Grey thread | What a player can observe = A tin spoon taps this jar twice when laid beside it. | Sound inside (DM only) = The last market bell.

  - dm_witchlight_borrowed_echo_booth | ['The three echo jars'] | PDF [] / HTML ['three-echo-jars']

**Цитати відповіді:**

- `chunk_28ae401fb5ad7000e1d8aac1` — Thread on the lid = Grey thread | What a player can observe = A tin spoon taps this jar twice when laid beside it. | Sound inside (DM only) = The last market bell.

{"adventure_group": "pdf_5dcfc61ef86267e75e59", "chunk_id": "chunk_28ae401fb5ad7000e1d8aac1", "document_id": "dm_witchlight_borrowed_echo_booth", "locator": "data/hw2/html/witchlight-borrowed-echo-booth.html", "pages": [], "sections": [{"anchor": "three-echo-jars", "fallback_section": false, "section": "The three echo jars"}, {"anchor": "three-echo-jars", "fallback_section": false, "section": "The three echo jars"}, {"anchor": "three-echo-jars", "fallback_section": false, "section": "The three echo jars"}, {"anchor": "three-echo-jars", "fallback_section": false, "section": "The three echo jars"}, {"anchor": "three-echo-jars", "fallback_section": false, "section": "The three echo jars"}, {"anchor": "three-echo-jars", "fallback_section": false, "section": "The three echo jars"}], "title": "The Borrowed Echo Booth | Witchlight Beer Festival", "version": "1.0"}

**Увесь фактично переданий контекст:**

### `chunk_28ae401fb5ad7000e1d8aac1` · The Borrowed Echo Booth | Witchlight Beer Festival

Документ dm_witchlight_borrowed_echo_booth, версія 1.0, PDF [], розділи [{'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}], locator `data/hw2/html/witchlight-borrowed-echo-booth.html`

The three echo jars

Vesper’s shelf, from left to right. Describe the signs; keep the contents to yourself until playback.

Thread on the lid | What a player can observe | Sound inside (DM only)

Thread on the lid = Green thread | What a player can observe = Cold water fogs the outside of this jar as if it were boiling. | Sound inside (DM only) = A kettle’s rising whistle.

Thread on the lid = Amber thread | What a player can observe = A grain of sugar rolls toward this jar even on a level shelf. | Sound inside (DM only) = Letha’s laugh, saved for Orris Reed.

Thread on the lid = Grey thread | What a player can observe = A tin spoon taps this jar twice when laid beside it. | Sound inside (DM only) = The last market bell.

### `chunk_e14c3ee5fc59739d60d5fbe4` · The Borrowed Echo Booth | Witchlight Beer Festival

Документ dm_witchlight_borrowed_echo_booth, версія 1.0, PDF [], розділи [{'anchor': 'finding-the-booth', 'fallback_section': False, 'section': 'Finding the booth'}, {'anchor': 'finding-the-booth', 'fallback_section': False, 'section': 'Finding the booth'}, {'anchor': 'finding-the-booth', 'fallback_section': False, 'section': 'Finding the booth'}], locator `data/hw2/html/witchlight-borrowed-echo-booth.html`

Finding the booth

Drop this optional stall between two festival stops. It stands between the bun cart and the empty-cask return in the beer garden. Vesper Thimble, the keeper, folds paper cups from yesterday’s menus. Visitors leave sounds in glass jars for someone else to collect.

All the noise of the fair follows you up to the striped awning. Under it, you can hear the tiny creak of a smile spreading across the paper bunting.

Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.

## cal_dev09

У At the Hour of Death як відчинити прохід через twin mirrors і хто знає цей спосіб?

Scope: `{"document_id": "trilemma_55", "version": "1.0"}`

**Відповідь:**

Надані документи не встановлюють відповіді на це запитання.

**Еталон для перевірки повноти:**

- Anyone who says, “Let me pass,” or similar can walk through the mirror, emerging from its twin.

  - trilemma_55 | ['THE TWIN MIRRORS'] | PDF [2] / HTML []

- Sierk and the Physician know this and use them.

  - trilemma_55 | ['THE TWIN MIRRORS'] | PDF [2] / HTML []

**Цитати відповіді:**

**Увесь фактично переданий контекст:**

### `chunk_b9d9ca3e5f52a711bce1fc49` · At the Hour of Death

Документ trilemma_55, версія 1.0, PDF [2], розділи [{'anchor': None, 'fallback_section': False, 'section': 'THE TWIN MIRRORS'}, {'anchor': None, 'fallback_section': False, 'section': 'THE TWIN MIRRORS'}], locator `data/hw2/downloads/trilemma_55.pdf`

THE TWIN MIRRORS

The smoky mirrors of polished steel in each inner chamber is paired with one in the Panopticon. Anyone who says, “Let me pass,” or similar can walk through the mirror, emerging from its twin. Sierk and the Physician know this and use them. If anyone ever rests near a mirror, Sierk carves a new piece for them, then sneaks to the study to place it.

### `chunk_87e46afc37b6e38c36307ada` · At the Hour of Death

Документ trilemma_55, версія 1.0, PDF [2], розділи [{'anchor': None, 'fallback_section': False, 'section': 'THE PANOPTICON OF SIERK'}, {'anchor': None, 'fallback_section': False, 'section': 'THE PANOPTICON OF SIERK'}, {'anchor': None, 'fallback_section': False, 'section': 'THE PANOPTICON OF SIERK'}], locator `data/hw2/downloads/trilemma_55.pdf`

THE PANOPTICON OF SIERK

A withered old man sits at a desk, carving playing pieces between three mirrors. Wisps of white beard trail from sunken cheeks and drape over his cotton shroud. If the panopticon is ever breached by anyone other than the Physician, the sustaining spell ends. Sierk weakens and dies an hour later. Despite this, Sierk is pleasant. “One ﬁ nal game, perhaps?” He is apologetic for the lack of refreshment, but sug- gests dice: if he loses, he will answer one question about the tomb. If he wins, his opponent must sit for a carving. If Sierk dies, the game board loses its power and all the tomb’s inhabitants are freed, including the oxen who noisi- ly return to life. The Physician soon ar- rives to cut into the old man’s skull for the crystalline wizard ﬂ ower inside. This is the embodiment of Sierk’s mag- ical ability, and the Physician’s reward for an eternity spent waiting.

v1.0 pg. 2/2

Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.

## cal_dev10

У At the Hour of Death які фігурки відповідають Physician і spider та на яких секторах вони стоять спочатку?

Scope: `{"document_id": "trilemma_55", "version": "1.0"}`

**Відповідь:**

За документом:
«Initially, four pieces are on the board, like so:

• A wooden beetle on wedge III (the physician in the bedchamber)

• An ivory phalanx on outer F (the skeletal phalanx on patrol)

• A clear glass spider on wedge IV (the spider in the fallen stables)

• A dancing goblin of rubbery plant gum on wedge V (games room)» [chunk_391403723c14f5108a7269b6]

**Еталон для перевірки повноти:**

- A wooden beetle on wedge III (the physician in the bedchamber)

  - trilemma_55 | ['THE OPENING ARRANGEMENT'] | PDF [2] / HTML []

- A clear glass spider on wedge IV (the spider in the fallen stables)

  - trilemma_55 | ['THE OPENING ARRANGEMENT'] | PDF [2] / HTML []

**Цитати відповіді:**

- `chunk_391403723c14f5108a7269b6` — Initially, four pieces are on the board, like so:

• A wooden beetle on wedge III (the physician in the bedchamber)

• An ivory phalanx on outer F (the skeletal phalanx on patrol)

• A clear glass spider on wedge IV (the spider in the fallen stables)

• A dancing goblin of rubbery plant gum on wedge V (games room)

{"adventure_group": "trilemma_55", "chunk_id": "chunk_391403723c14f5108a7269b6", "document_id": "trilemma_55", "locator": "data/hw2/downloads/trilemma_55.pdf", "pages": [2], "sections": [{"anchor": null, "fallback_section": false, "section": "THE OPENING ARRANGEMENT"}, {"anchor": null, "fallback_section": false, "section": "THE OPENING ARRANGEMENT"}, {"anchor": null, "fallback_section": false, "section": "THE OPENING ARRANGEMENT"}, {"anchor": null, "fallback_section": false, "section": "THE OPENING ARRANGEMENT"}, {"anchor": null, "fallback_section": false, "section": "THE OPENING ARRANGEMENT"}, {"anchor": null, "fallback_section": false, "section": "THE OPENING ARRANGEMENT"}], "title": "At the Hour of Death", "version": "1.0"}

**Увесь фактично переданий контекст:**

### `chunk_391403723c14f5108a7269b6` · At the Hour of Death

Документ trilemma_55, версія 1.0, PDF [2], розділи [{'anchor': None, 'fallback_section': False, 'section': 'THE OPENING ARRANGEMENT'}, {'anchor': None, 'fallback_section': False, 'section': 'THE OPENING ARRANGEMENT'}, {'anchor': None, 'fallback_section': False, 'section': 'THE OPENING ARRANGEMENT'}, {'anchor': None, 'fallback_section': False, 'section': 'THE OPENING ARRANGEMENT'}, {'anchor': None, 'fallback_section': False, 'section': 'THE OPENING ARRANGEMENT'}, {'anchor': None, 'fallback_section': False, 'section': 'THE OPENING ARRANGEMENT'}], locator `data/hw2/downloads/trilemma_55.pdf`

THE OPENING ARRANGEMENT

Initially, four pieces are on the board, like so:

• A wooden beetle on wedge III (the physician in the bedchamber)

• An ivory phalanx on outer F (the skeletal phalanx on patrol)

• A clear glass spider on wedge IV (the spider in the fallen stables)

• A dancing goblin of rubbery plant gum on wedge V (games room) To the touch, the pieces feel somehow alive, like holding a sleeping mouse that might start wriggling any second.

### `chunk_3397d4a5b42cdcd29b0d8e38` · At the Hour of Death

Документ trilemma_55, версія 1.0, PDF [2], розділи [{'anchor': None, 'fallback_section': False, 'section': 'COMPELLED BY THE GAME'}, {'anchor': None, 'fallback_section': False, 'section': 'COMPELLED BY THE GAME'}, {'anchor': None, 'fallback_section': False, 'section': 'COMPELLED BY THE GAME'}], locator `data/hw2/downloads/trilemma_55.pdf`

COMPELLED BY THE GAME

Each of the playing pieces carved by Sierk are magical tokens used to con- trol the living subjects they depict. When placed on the board, they compel behavior: placing a piece on an inner wedge or the bullseye will cause the subject to travel to the correspond- ing room if at all possible, and remain

there. (Although, only Sierk and the Physician know how to reach the cen- tral Panopticon.) Placing a piece on an outer ring segment is different: this compels the subject to take up a counter-clockwise patrol duty along the outer corridor. Subjects move slowly, taking a full hour to make the circuit. The outer segment number indicates when the subject will pass the study (room I): a piece placed on outer ring segment A will pass the study at the start of each hour; segment B arrives ten minutes later, segment D at half past, etc. Removing a piece from the board, or destroying pieces or the board has no ef- fect; the compulsion continues based on each piece’s last position on the board.

Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.

## cal_dev11

Яке свідчення про ancient Martoi потрібне Agya of the Jyx?

Scope: `{}`

**Відповідь:**

Надані документи не встановлюють відповіді на це запитання.

**Еталон для перевірки повноти:**

- Needs: Evidence of the ancient Martoi and their poisonous weapons

  - trilemma_49 | ['AGYA OF THE JYX'] | PDF [1] / HTML []

**Цитати відповіді:**

**Увесь фактично переданий контекст:**

### `chunk_b1074706d65a1a2a1074e392` · The Raindrinkers

Документ trilemma_49, версія 1.0, PDF [1], розділи [{'anchor': None, 'fallback_section': False, 'section': 'AGYA OF THE JYX'}, {'anchor': None, 'fallback_section': False, 'section': 'AGYA OF THE JYX'}], locator `data/hw2/downloads/trilemma_49.pdf`

AGYA OF THE JYX

Description: Relatively youthful, vig- orous, lean, clear eyed, lilting voice ready for singing Mannerisms: Precise, relentless ques- tions, paces when not seated, inter- rupts when excited Alooﬂ y hostile at ﬁ rst, Agya warms or cools to outsiders as the rest of the council does. When she likes people, she helps enthusiastically. When she doesn’t, she suggests they be executed, or at least expelled. If brought around she shrugs off her previous disposition as adapting to circumstances. Wants: Sketches of ruins, ancient books, proof that the Jyx’s old prey still survive Needs: Evidence of the ancient Martoi and their poisonous weapons Has: Litanies of History, The Voice of the Past, ﬁ ne boning knives, the se- cret of singing forth rain

### `chunk_d7f9c6f39baf3adbdf52800b` · Veil of the Once-Queen

Документ trilemma_31, версія 1.01, PDF [1], розділи [{'anchor': None, 'fallback_section': False, 'section': 'MARTOI'}, {'anchor': None, 'fallback_section': False, 'section': 'MARTOI'}, {'anchor': None, 'fallback_section': False, 'section': 'MARTOI'}, {'anchor': None, 'fallback_section': False, 'section': 'MARTOI'}], locator `data/hw2/downloads/trilemma_31.pdf`

MARTOI

the other

may

shift itself is tible, as if thi way all along forms wit them. shufﬂ ably.

Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.

## cal_dev12

До якого народу за замовчуванням належать прийняті до Raindrinkers чужинці?

Scope: `{}`

**Відповідь:**

Надані документи не встановлюють відповіді на це запитання.

**Еталон для перевірки повноти:**

- Those who are adopted into the Raindrinkers become Hendri by default.

  - trilemma_49 | ['THE HENDRI'] | PDF [2] / HTML []

**Цитати відповіді:**

**Увесь фактично переданий контекст:**

### `chunk_4e3d29df09ad10e24804db06` · The Raindrinkers

Документ trilemma_49, версія 1.0, PDF [2], розділи [{'anchor': None, 'fallback_section': False, 'section': 'THE HENDRI'}, {'anchor': None, 'fallback_section': False, 'section': 'THE HENDRI'}], locator `data/hw2/downloads/trilemma_49.pdf`

THE HENDRI

The Hendri are a people of mixed or- igins that uniﬁ ed and emerged fully within the Raindrinker tradition. They are the source of many innovations to ease the constant rain-soaked travel of the caravans. Those who are adopted into the Raindrinkers become Hendri by default. While Tatien was born into an old family of the Hendri, her hus- band was found poisoned, healed, and adopted into caravan life. Hendri car- avans trace the newest routes, seeking survivors of broken settlements to aid or absorb as the situation demands.

### `chunk_972717a39a0f042c9b53f6f7` · The Raindrinkers

Документ trilemma_49, версія 1.0, PDF [1], розділи [{'anchor': None, 'fallback_section': False, 'section': 'COUNCIL WAGON'}, {'anchor': None, 'fallback_section': False, 'section': 'COUNCIL WAGON'}], locator `data/hw2/downloads/trilemma_49.pdf`

COUNCIL WAGON

The elders of a caravan, including the council for the great caravan, convene in a wagon owned by all. It holds cul- tural treasures and artifacts of the Raindrinker peoples. It is also where the most formal litanies are recited and taught, especially the Voice of the Past. While celebration and work hap- pen out in the rain, debate is reserved for the council wagon.

### `chunk_518effc8e8d8cd93d3a189b6` · The Raindrinkers

Документ trilemma_49, версія 1.0, PDF [1], розділи [{'anchor': None, 'fallback_section': False, 'section': 'DRINKING HEAVEN’S WATERS'}, {'anchor': None, 'fallback_section': False, 'section': 'DRINKING HEAVEN’S WATERS'}], locator `data/hw2/downloads/trilemma_49.pdf`

[PDF_PAGE=1]

DRINKING HEAVEN’S WATERS

When clear skies suddenly turn stormy, people look for the strange wagons of the Raindrinkers sliding over the mud, collecting the rain as they go. These no- madic peoples know a terrible truth: the earth’s waters are tainted. By drinking only rain, they seek to avoid the loss of their memories and culture. Dedicated to preserving their history, the Rain- drinker Council of Elders is eager to meet with travellers that cross the car- avan’s path. They trade in lost answers and word of distant places.

Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.

## cal_missing

Яка точна дата народження Nell Vey?

Scope: `{"document_id": "dm_redwater_nell_vey"}`

**Відповідь:**

Надані документи не встановлюють відповіді на це запитання.

**Еталон для перевірки повноти:**

Full 2082-character Nell note gives no birth date. Search born/birth/date; human reference review remains pending.

**Цитати відповіді:**

**Увесь фактично переданий контекст:**

### `chunk_865209ac60e8f23f04e33458` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'note-title', 'fallback_section': False, 'section': 'Nell Vey, the Ferry Tally Clerk'}, {'anchor': 'note-title', 'fallback_section': False, 'section': 'Nell Vey, the Ferry Tally Clerk'}], locator `data/hw2/html/redwater-nell-vey.html`

Nell Vey, the Ferry Tally Clerk

NPC brief · Optional homebrew scene · Version 1.0 · 24 November 2026

### `chunk_194d8536fff494c9dffde280` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}, {'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}, {'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}, {'anchor': 'meeting-nell', 'fallback_section': False, 'section': 'Meeting Nell at the west landing'}], locator `data/hw2/html/redwater-nell-vey.html`

Meeting Nell at the west landing

After the party’s first round of interviews, a cooper mentions seeing a late fare in the ferry ledger on the night Marcus Redwood died. He saw the entry, not the boat. If the players follow up, take them to the west landing. Nell Vey, the ferry tally clerk, is there flattening a curled ledger page with her cold teacup.

“Oh, I remember that crossing. Now, are you asking how many fares I took, or how many boots got wet?”

Play Nell as exact about her work and loose about everything else. She calls the cooper “the barrel fellow” even when he is standing right there.

### `chunk_0a9433f232428b5da94f68d9` · Nell Vey, the Ferry Tally Clerk | Murder in Redwater

Документ dm_redwater_nell_vey, версія 1.0, PDF [], розділи [{'anchor': 'duplicate-receipt', 'fallback_section': False, 'section': 'The duplicate behind the blue tide board'}, {'anchor': 'duplicate-receipt', 'fallback_section': False, 'section': 'The duplicate behind the blue tide board'}, {'anchor': 'duplicate-receipt', 'fallback_section': False, 'section': 'The duplicate behind the blue tide board'}], locator `data/hw2/html/redwater-nell-vey.html`

The duplicate behind the blue tide board

The duplicate freight receipt is tucked behind the blue tide board at the west landing. Hand the players this line: Second bell / one red satchel / freight / two coppers. There is no sender or recipient on the slip.

The receipt settles what the fare bought. Only Nell’s testimony says who was aboard. If the players put the slip in front of the cooper, he rubs out the word “passenger” in his own notes; he has no name to put in its place.

Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.

## cal_wrong_scope

Що означає квадратна позначка в журналі Nell Vey?

Scope: `{"document_id": "dm_witchlight_borrowed_echo_booth"}`

**Відповідь:**

Надані документи не встановлюють відповіді на це запитання.

**Еталон для перевірки повноти:**

Full Borrowed Echo Booth note does not mention Nell Vey or her ledger. Explicitly wrong adventure scope; do not use the Nell note. Human reference review remains pending.

**Цитати відповіді:**

**Увесь фактично переданий контекст:**

### `chunk_28ae401fb5ad7000e1d8aac1` · The Borrowed Echo Booth | Witchlight Beer Festival

Документ dm_witchlight_borrowed_echo_booth, версія 1.0, PDF [], розділи [{'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}, {'anchor': 'three-echo-jars', 'fallback_section': False, 'section': 'The three echo jars'}], locator `data/hw2/html/witchlight-borrowed-echo-booth.html`

The three echo jars

Vesper’s shelf, from left to right. Describe the signs; keep the contents to yourself until playback.

Thread on the lid | What a player can observe | Sound inside (DM only)

Thread on the lid = Green thread | What a player can observe = Cold water fogs the outside of this jar as if it were boiling. | Sound inside (DM only) = A kettle’s rising whistle.

Thread on the lid = Amber thread | What a player can observe = A grain of sugar rolls toward this jar even on a level shelf. | Sound inside (DM only) = Letha’s laugh, saved for Orris Reed.

Thread on the lid = Grey thread | What a player can observe = A tin spoon taps this jar twice when laid beside it. | Sound inside (DM only) = The last market bell.

### `chunk_968beee930a881465c520af7` · The Borrowed Echo Booth | Witchlight Beer Festival

Документ dm_witchlight_borrowed_echo_booth, версія 1.0, PDF [], розділи [{'anchor': 'closing-chime', 'fallback_section': False, 'section': 'The closing chime'}, {'anchor': 'closing-chime', 'fallback_section': False, 'section': 'The closing chime'}], locator `data/hw2/html/witchlight-borrowed-echo-booth.html`

The closing chime

At the third chime, Vesper ties down the awning. If the puzzle is still open, she keeps the jars sealed overnight and puts Orris first in line for tomorrow. If he heard the laugh, he sends the party away with warm sugared pears. Count one more than there are people in the party: he still packs an extra out of habit.

Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.
