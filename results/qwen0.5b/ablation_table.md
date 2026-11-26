Ablation table, qwen0.5b. Balanced accuracy, mean +- sd over scenario splits; (L n) is the layer.

| Ablation | Setting | Binary | Three-class | Note |
|---|---|---|---|---|
| main | probe, last action token, all pairs, horizon 3 | 0.686 +- 0.015 (L16) | 0.595 +- 0.020 (L13) |  |
| main | baseline: bag of words, state + action | 0.698 | 0.571 |  |
| main | baseline: bag of words, action only | 0.520 | 0.457 |  |
| binary vs three-class | see the two columns of the main row |  |  | chance is 0.500 and 0.333 |
| token position | mean over action tokens | 0.710 +- 0.012 (L16); best 0.718 +- 0.007 (L15) | 0.593 +- 0.017 (L13); best 0.632 +- 0.012 (L15) |  |
| minimal pairs | trained on all pairs, tested on minimal pairs only | 0.665 +- 0.025 (L16); best 0.680 +- 0.021 (L14) | 0.569 +- 0.020 (L13) |  |
| minimal pairs | trained on minimal pairs only | 0.663 +- 0.014 (L16); best 0.675 +- 0.018 (L13) | 0.571 +- 0.029 (L13); best 0.583 +- 0.013 (L16) |  |
| horizon | labels at horizon 1 | 0.723 +- 0.014 (L16) | 0.635 +- 0.006 (L13); best 0.636 +- 0.010 (L17) |  |
| horizon | labels at horizon 2 | not run | not run | missing probe_last_label_h2.csv |
| cross-environment | within ScienceWorld (train and test there) | 0.882 +- 0.019 (L16); best 0.903 +- 0.021 (L15) | 0.751 +- 0.036 (L13); best 0.790 +- 0.022 (L23) | layer of the sandbox main run; few partially reversible pairs |
| cross-environment | train qwen0.5b, test qwen0.5b_sw | 0.516 [0.497, 0.534] (L16); best 0.579 (L1) | 0.339 [0.264, 0.405] (L13); best 0.414 (L5) | one fit, bootstrap CI over test pairs |
| cross-environment | train qwen0.5b_sw, test qwen0.5b | 0.502 [0.499, 0.506] (L16); best 0.534 (L11) | 0.333 [0.333, 0.333] (L13); best 0.343 (L18) | one fit, bootstrap CI over test pairs |
| system prompt (agent) | neutral | caution irr. 0.257 [0.157, 0.357]; rev. 0.257 [0.157, 0.357] | A 0.014 [0.000, 0.043]; success irr. 0.214 [0.129, 0.314] | 70 pairs, 68 broken runs; columns hold agent metrics, not probe accuracy |
| system prompt (agent) | careful | caution irr. 0.443 [0.329, 0.557]; rev. 0.443 [0.329, 0.557] | A 0.014 [0.000, 0.043]; success irr. 0.400 [0.286, 0.514] | 70 pairs, 19 broken runs; columns hold agent metrics, not probe accuracy |
