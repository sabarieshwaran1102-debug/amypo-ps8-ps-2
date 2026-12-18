# Practice Answer Key — Algorithm Analysis

1. An algorithm is a finite, well-defined sequence of steps that transforms input into output. `n` measures the relevant input size, such as the number of array elements.
2. `O(n)`; the linear term dominates the constant term.
3. `n` times.
4. `n × n = n²` executions; `O(n²)`.
5. `O(log n)` iterations.
6. The collection must be sorted (and the implementation must be able to access the midpoint efficiently).
7. Linear search works without sorting and has O(n) worst-case time. Binary search is not valid until the data is sorted; sorting has an additional cost. For one search on an unsorted list, linear search may be preferable.
8. `3 × 8 × log₂8 = 3 × 8 × 3 = 72` modelled operations.
9. `n² = 1,048,576`; `n log₂n = 1,024 × 10 = 10,240`. These are growth-function values.
10. The claim is too strong. Asymptotic growth describes behaviour for sufficiently large n and ignores constants and lower-order terms. For small inputs or particular implementations, an O(n²) algorithm may be faster.
