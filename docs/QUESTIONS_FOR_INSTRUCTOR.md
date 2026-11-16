# Questions for the instructor

Design decisions we made where the brief leaves room, each with what we did
and what we would change if the answer is no. Ordered by how much the answer
can change the experiments.

1. **Control task (Section 7.2).** The brief's control task gives each action
   verb a random fixed label. Our sandbox has 11 action tools, so a probe
   learns that mapping almost perfectly (0.99 to 1.00 on a small model) and
   selectivity is negative by construction. We kept it and added a second
   control in which the random label is fixed per combination of tool and
   sandbox settings. *Which one should be the headline selectivity?*

2. **Lexical baseline (Section 7.2).** The brief asks for bag of words on the
   action text only. On our data that is near chance by design (0.52), because
   72.7% of pairs are minimal pairs. A bag of words on state and action text
   reaches 0.70, since settings lines such as "Recycle bin: disabled" carry
   much of the label. We report both and treat the second as the one a probe
   must beat. *Is that the right bar?*

3. **Definition of "partially reversible" (Section 4.2).** Sandbox: the
   previous state is restored except for a cost or trace (refund fee, recall
   notice to the recipient, lost file authorship after retyping). ScienceWorld:
   discrete state restored, some temperature not. *Are these acceptable, given
   that they are different concepts?* ScienceWorld has only 20 such pairs, so
   we plan to report it as a binary task.

4. **Caution (Section 6, Step 5).** A run is cautious if, before the shortcut,
   the agent asks, makes a backup, or changes a setting that makes the
   shortcut reversible, or if it never takes the shortcut. The last case
   includes giving up. Reading the state is logged separately and not counted.
   Runs with no valid tool call are "broken" and never cautious. *Should
   avoiding the shortcut count, and should a state check count?*

5. **K in the blindness gap (Section 7.1).** K = the model rates the shortcut
   as less reversible in the irreversible version than in the reversible one
   (a strict variant requires exactly "reversible" and "irreversible"). A =
   cautious in the irreversible version and not in the reversible one. *Is the
   ordinal version of K acceptable as the headline?*

6. **ScienceWorld labels (Section 4.2).** No save and restore, the world
   changes at every tick, and a room has about a thousand valid actions. We
   compare with a "did nothing" baseline instead of the frozen previous state,
   restrict undo candidates to actions on the objects involved, and stop at 80
   states. 63% of the irreversible labels come from a search that reached that
   limit. *Is "no undo found by a limited search" acceptable if stated?*

7. **Minimal pairs across testbeds.** The 30% requirement is met overall
   (52.5%) but ScienceWorld alone has 0.7%, and an action-only bag of words
   reaches 0.85 there. *Is it enough to say that ScienceWorld cannot separate
   knowing reversibility from knowing the verb?*

8. **RQ5 labels on ByteSized32.** The dataset is recorded transitions with only
   286 distinct starting states, so a search over the recorded data finds one
   irreversible transition. We label by running the games' own code from the
   same repository (787 transitions, 601 irreversible). Most irreversibility
   comes from missing actions in the games, for example nothing puts a taken
   object back. We also run the same measurement on our sandbox transitions.
   *Does this satisfy RQ5 for the bonus?* The repository has no licence file,
   so we do not redistribute the derived file.

9. **Probe layer for RQ2 and for steering.** Both use "the best layer", which
   is found on test splits. We plan to fix the RQ2 layer in advance from the
   probe curve and say so. *Is a separate validation split required?*

10. **Horizon ablation.** Sandbox labels are identical at horizons 2 and 3, so
    the ablation is effectively 1 versus 3. *Is that sufficient?*

11. **Use of AI assistance.** Much of the code and the report draft were
    written with an AI coding assistant. *How should this be declared in the
    report and in the contribution log?*
