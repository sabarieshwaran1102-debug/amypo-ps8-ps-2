# Resistors in Parallel

## Learning goals
- Calculate equivalent resistance for parallel branches.
- Explain current division and equal branch voltage.

## Rules
For resistors in parallel:

\[
\frac{1}{R_{eq}} = \frac{1}{R_1}+\frac{1}{R_2}+\cdots+\frac{1}{R_n}
\]

Each branch has the same voltage across it. The total current is the sum of branch currents:

\[
I_s = I_1 + I_2 + \cdots + I_n
\]

For two resistors only, the equivalent resistance can also be written as:

\[
R_{eq}=\frac{R_1R_2}{R_1+R_2}
\]

## Worked example
A 6 Ω resistor and a 3 Ω resistor are connected in parallel across 12 V.

\[
R_{eq}=\frac{6\times3}{6+3}=2\,\Omega
\]

The branch currents are `I1 = 12/6 = 2 A` and `I2 = 12/3 = 4 A`; the source current is 6 A. Also, `12 V / 2 Ω = 6 A`.

## Reasoning checks
- Equivalent resistance of positive resistors in parallel is less than the smallest branch resistance.
- Adding another parallel branch decreases equivalent resistance.
- A lower-resistance branch draws more current when branch voltage is the same.

## Common mistakes
- Adding parallel resistances directly.
- Assuming current is identical in all parallel branches.
- Forgetting to add branch currents to get source current.
