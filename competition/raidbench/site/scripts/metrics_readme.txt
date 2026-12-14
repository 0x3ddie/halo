ClashBench    Entry benchmark    Development set

Run the commands from this extracted directory with Python 3.9 or newer. The scorer only needs the Python standard library. No model credentials are included. The data covers 12 public synthetic bases, each scored for four entry sides.

1. Test the installation

   python3 score.py always-south.jsonl

   Expect 12 valid replies, 2.00 mean stars and about 73.35% destruction. The CSV contains recorded simulation results. The scorer looks up the appropriate result for each choice.

2. Run a model

   Give the model only the messages array from one row of prompts.jsonl at a time. Start each case with a fresh conversation. Keep the case ID, other rows, examples, score table and all prior feedback outside the conversation. Record the model revision and decoding settings. Set the same output limit, sampling settings and retry policy for all participants.

   Copy blank-submission.jsonl to answers.jsonl. Replace each null with the model's raw answer as a JSON string. One valid row looks like this.

   {"case_id":"b01","response":"E"}

   Submit one uppercase compass letter per case. N, E, S and W are legal. Leading and trailing whitespace is ignored. Each choice selects the center tile on that side of the map. The army, seed and state-dependent deployment rules remain fixed for the case.

   python3 score.py answers.jsonl --out score.json

   An empty raw answer, repeated case or illegal letter counts as invalid. A missing row or null counts as missing. Both receive zero stars and zero destruction across the 12-case average. The script rejects malformed JSON envelopes and unknown case IDs. Repeat a failed transport separately with unchanged parameters. Preserve incomplete results instead of ranking them as completed evaluations.

3. Check whether the scout helps

   python3 compare.py shuffle shuffled-prompts.jsonl

   This command produces a fixed permutation with no matching boards. It refuses to overwrite an existing file. Feed just the messages arrays to the same model under the same conditions. Each shuffled prompt has the original target case ID outside the model input. Keep that ID in shuffled-answers.jsonl so the scorer applies the answer to the original target. Each scout appears once. Only the scouting information changes between the two arms.

   python3 compare.py compare answers.jsonl shuffled-answers.jsonl

   The result reports correct-map scores minus wrong-map scores and includes every pair. A fixed policy has zero difference. With only 12 boards and one permutation, a positive difference is exploratory evidence. It cannot establish generalization.

Each simulated raid earns one star per achievement. Destroy the Town Hall, reach at least 50% destruction, and destroy all buildings. Compare mean stars before mean destruction. The simulator approximates game behavior. These public cases contain no hidden test layouts. They are intended for development and are unsuitable for a secret evaluation.
