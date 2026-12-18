# Sorting Algorithms

## Learning goals
- Explain the purpose of sorting.
- Compare introductory sorting algorithms at a high level.
- Relate algorithm design to time complexity.

## Insertion sort
Builds a sorted portion one item at a time by inserting the next item into its correct position.
- Best case on already sorted input: `O(n)` for a typical implementation.
- Average and worst case: `O(n²)`.
- Useful for small inputs and nearly sorted data.

## Merge sort
Divides the input into halves, sorts each half recursively, then merges the sorted halves.
- Typical time complexity: `O(n log n)` in best, average, and worst cases.
- Requires additional memory for the merge process in common array implementations.

## Comparison example
For input size 1,024, the scale of `n²` is 1,048,576, whereas `n log₂ n` is 10,240. These are growth-function values, not exact execution times or guaranteed comparison counts for every implementation.

## Common mistakes
- Claiming all sorting algorithms have the same complexity.
- Confusing an algorithm's time complexity with its space complexity.
- Treating a growth-function value as an exact measured runtime.
