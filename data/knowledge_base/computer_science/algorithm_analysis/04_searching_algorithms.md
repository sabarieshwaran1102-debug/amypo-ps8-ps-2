# Searching Algorithms

## Learning goals
- Explain linear search and binary search.
- Identify the precondition required for binary search.
- Compare their time complexity.

## Linear search
Linear search examines elements one by one until the target is found or the collection ends.
- Best case: `O(1)` when the first element matches.
- Worst case: `O(n)` when the target is last or absent.
- It does not require sorted input.

## Binary search
Binary search repeatedly compares the target with the middle element and discards half of the remaining search interval.
- It requires the data to be sorted and indexed or otherwise efficiently accessible at the midpoint.
- Worst-case time complexity: `O(log n)` comparisons.

## Worked example
A sorted list contains 32 elements. Binary search needs at most about `log₂(32) + 1 = 6` midpoint checks under a common comparison-count convention. Exact comparison count depends on whether the target is present and on the implementation.

## Comparison
Linear search is simple and works on unsorted collections. Binary search can be much faster for large sorted collections, but sorting or maintaining the collection in sorted order may have a cost.

## Common mistakes
- Applying binary search to unsorted data.
- Describing binary search as O(n) because it examines multiple elements.
- Ignoring the cost of sorting when comparing complete workflows.
