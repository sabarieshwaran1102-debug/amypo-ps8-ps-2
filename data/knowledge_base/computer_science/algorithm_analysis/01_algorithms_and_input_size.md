# Algorithms and Input Size

## Learning goals
- Define an algorithm and identify its input and output.
- Explain why input size is important when analysing performance.
- Count basic operations in simple pseudocode.

## Core concepts
An **algorithm** is a finite, well-defined sequence of steps for solving a problem. An algorithm should specify how inputs are transformed into outputs and should terminate for valid inputs within its stated conditions.

**Input size** is a measure of the amount of data processed. It is commonly represented by `n`, but the appropriate measure depends on the problem: number of array elements, characters in a string, vertices or edges in a graph, or number of digits in an integer.

An **operation count** estimates how many elementary steps an algorithm performs as a function of input size. It provides a machine-independent way to reason about growth, though actual running time also depends on implementation and hardware.

## Worked example
A loop visits each element of an array exactly once:

```text
for i from 0 to n - 1:
    process(A[i])
```

The body executes `n` times. If each body execution performs a constant amount of work, the total work grows linearly with `n`.

## Analysis questions
- What is the input-size variable?
- Which operation is being counted?
- How many times does the operation execute?
- Does the count depend on the input values, not just input size?

## Common mistakes
- Treating `n` as a fixed value instead of a variable.
- Counting lines of source code rather than operations as input grows.
- Confusing measured execution time with asymptotic complexity.
