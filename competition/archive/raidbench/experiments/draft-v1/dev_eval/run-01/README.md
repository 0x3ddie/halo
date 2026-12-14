# Checkpoint 229 on the 12 development boards

Tuned Inkling tied the scripted air army on every Split Keep base. It returned exactly that army in all 36 samples. Base Inkling failed to submit a legal army on any of its 36 samples.

| Army selector | Legal drafts | Mean stars | Mean destruction |
|---|---:|---:|---:|
| Base Inkling | 0/36 | 0.00 | 0.00% |
| Tuned Inkling | 36/36 | 2.08 | 77.84% |
| Scripted air | 12/12 | 2.08 | 77.84% |

One base earned three stars and the other eleven earned two. Base Inkling made 18 stat lookups, returned 108 empty answers, and exhausted the validator's correction limit. Its scores are draft failures and no battles took place for that arm. The decoder used the tokenizer's default thinking effort and the same 4,096-token cap for both arms.

The [replay pack](dev-raid-replays.zip) includes the offline gallery, per-sample scores and all 12 distinct verified battles. Unzip the file and open `index.html`. Each legal draft used the same deployment controller and battle seed as the other arms on its base. Matching armies on the same board share a playback file.

The [paired scores](summary.json), [independent audit](independent-audit.json), [model drafts](drafts.json), [visible model answers](turns.json), [backend settings](backend.json) and [Modal call](modal-call.json) identify this comparison. No frozen test board was generated, played or scored.

The [previous five-candidate development scores](prior-dev-comparators.json) provide context for the fixed strategy. A different army scored higher on five of the twelve bases. On base 900002, the earlier electro-air army earned three stars and 100% destruction, while checkpoint 229 earned two stars and 78.022%. Those alternative armies were outside this three-arm evaluation.
