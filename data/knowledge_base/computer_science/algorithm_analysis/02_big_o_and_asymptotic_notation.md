# Big-O and Asymptotic Complexity

## Learning goals
- Interpret Big-O notation as an asymptotic upper bound.
- Recognize common growth classes.
- Simplify operation-count expressions by focusing on dominant growth.

## Big-O idea
Big-O notation describes an asymptotic upper bound on how a function grows. It abstracts away constant factors and lower-order terms for sufficiently large input sizes.

Examples:
- `3n + 8` is `O(n)`.
- `5n² + 2n + 1` is `O(n²)`.
- `7` is `O(1)`.

Big-O is often used to describe worst-case time complexity, but the notation itself is an upper-bound notation; always state whether a task asks for best, average, or worst case.

## Common growth classes (in increasing order for large n)
- `O(1)` — constant.
- `O(log n)` — logarithmic.
- `O(n)` — linear.
- `O(n log n)` — linearithmic.
- `O(n²)` — quadratic.
- `O(n³)` — cubic.
- `O(2ⁿ)` — exponential.

## Worked example
An algorithm performs `4n² + 10n + 6` basic operations. The `n²` term dominates for sufficiently large `n`, so the function is `O(n²)`.

## Important distinction
`O(n)` and `O(n²)` are not interchangeable. For large input sizes, quadratic growth increases much faster than linear growth. Big-O does not provide an exact runtime for a particular computer.

## Common mistakes
- Keeping constant factors when only asymptotic class is requested.
- Dropping the dominant term instead of lower-order terms.
- Claiming Big-O always means worst case without checking the problem's stated case.
