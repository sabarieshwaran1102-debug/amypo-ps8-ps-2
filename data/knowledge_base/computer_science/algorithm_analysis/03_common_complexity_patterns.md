# Common Complexity Patterns

## Learning goals
- Infer time complexity from simple loops and nested loops.
- Recognize logarithmic behaviour from repeated multiplication or division.
- Describe assumptions used in operation-count analysis.

## Typical patterns
- A fixed number of statements: `O(1)`.
- One loop from 1 through n with constant work: `O(n)`.
- Two nested loops each running n times: `O(n²)`.
- Three nested loops each running n times: `O(n³)`.
- Repeatedly doubling or halving a value until it reaches n or 1: commonly `O(log n)` iterations.
- A loop doing O(n) work inside an O(log n) outer process: commonly `O(n log n)`.

## Worked examples
**Single loop:**
```text
for i from 1 to n:
    print(i)
```
The body runs n times: `O(n)`.

**Nested loops:**
```text
for i from 1 to n:
    for j from 1 to n:
        print(i, j)
```
The inner body runs `n × n = n²` times: `O(n²)`.

**Halving loop:**
```text
x = n
while x > 1:
    x = floor(x / 2)
```
The value is halved each iteration, so the number of iterations is proportional to `log₂ n`: `O(log n)`.

## Analysis caution
Loop bounds and dependencies matter. A nested loop is not automatically O(n²); analyse the actual number of iterations. For example, a triangular nested loop may perform approximately `n(n+1)/2` operations, which is still O(n²).

## Common mistakes
- Assuming every nested loop is quadratic without inspecting its bounds.
- Treating a halving loop as linear.
- Ignoring work performed inside the loop body.
