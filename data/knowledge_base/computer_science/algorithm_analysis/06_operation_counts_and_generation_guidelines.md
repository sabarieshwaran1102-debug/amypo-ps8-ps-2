# Operation Counts and Question-Generation Guidelines

## Operation-count method
1. Identify the input-size variable and what it measures.
2. Identify the basic operation to count (comparison, assignment, arithmetic operation, or loop-body execution).
3. Determine how many times the operation executes.
4. Express the count as a function of `n`.
5. Simplify asymptotically when requested, stating the case and assumptions.
6. Check small input values to see whether the count is plausible.

## Formula notes
For a divide-by-two process, the number of iterations is logarithmic because after `k` steps the remaining size is approximately `n/2^k`. The process reaches a constant size when `2^k` is on the order of n, so `k` is on the order of `log₂ n`.

For a double nested loop with each loop running n times, the total inner-body executions are `n²`. For a triangular nested loop, the sum is `1 + 2 + ... + n = n(n+1)/2`, also `O(n²)`.

## Question-generation guidance
- State the pseudocode or describe the algorithm precisely enough to count operations.
- Define input size and the operation to count.
- Specify best, average, or worst case when input arrangement matters.
- State whether input is sorted for binary search.
- Distinguish comparisons, assignments, total operations, time complexity, and space complexity.
- Avoid claiming exact runtime from Big-O alone.
- If using a formula such as `T(n) = c n log₂ n`, define the constant `c` and clarify what the model counts.

## Bloom-level task stems
- **Remember:** State the meaning of O(n).
- **Understand:** Explain why binary search requires sorted data.
- **Apply:** Determine the number of executions of a loop for a given n.
- **Analyze:** Compare two pseudocode fragments and derive their growth rates.
- **Evaluate:** Justify which search strategy is suitable under stated data and update constraints.
- **Create:** Design pseudocode for a task and provide a reasoned complexity analysis.

## Validation checklist
- Pseudocode and loop limits are unambiguous.
- Input size is defined.
- The counted operation is specified.
- The complexity answer matches the actual loop or algorithm.
- Any scaling constant in the stated cost model is included in the question and answer.
