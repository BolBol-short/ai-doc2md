# A Field Note on Seepage and Storage in Small Earth Reservoirs

## 1. Purpose

Small earth reservoirs lose water by seepage through the bank and through the floor. This note gives the working relations that a district technician needs in order to estimate those losses from a few measurements. It draws on readings taken at 24 sites between 15 November 2023 and 9 March 2024.

## 2. Flow through the bank

For a saturated bank of roughly uniform soil, the discharge through a section is proportional to the head difference and inversely proportional to the length of the flow path. The constant of proportionality is the hydraulic conductivity of the soil.

$$
Q = -kA\frac{h_2 - h_1}{L}
$$

Here the head is measured in standpipes set 3.8 metres apart. The negative sign records that water moves from the higher head towards the lower one. A conductivity between 4 and 6 millimetres per day was typical of the compacted clays examined.

## 3. Movement of a tracer

A dye released upstream of the bank does not arrive all at once. It spreads about a centre that travels with the pore velocity, and the concentration at a distance and a time follows a bell-shaped curve.

$$
C\left(x, t\right) = \frac{M}{\sqrt{4\pi Dt}}\exp\left(-\frac{\left(x - vt\right)^2}{4Dt}\right)
$$

The dispersion coefficient is fitted to the observed peak. In the trial at the eastern site the peak arrived after 46 hours, and the tail was still detectable 8 days later.

## 4. Averaging readings

Readings from several standpipes are not equally reliable. Where a pipe is known to be partly blocked, its reading should count for less, and a weighted mean serves the purpose.

$$
\bar{q} = \frac{\sum_{i=1}^{N} w_i q_i}{\sum_{i=1}^{N} w_i}
$$

Weights are chosen before the readings are taken, from the result of a simple recovery test in each pipe, so that the choice cannot be influenced by the values themselves.

## 5. Keeping the account

The volume in storage at the end of a period is the starting volume plus everything that came in, less everything that went out. Inflow includes rain on the water surface, and outflow includes draw-off, seepage and evaporation.

$$
V\left(T\right) = V_0 + \int_0^T \left(Q_{\text{in}}\left(t\right) - Q_{\text{out}}\left(t\right)\right) dt
$$

In practice the integral is replaced by a daily sum. An error of 5 percent in the area of the water surface changes the evaporation term more than any plausible error in the gauge readings.

## 6. Depth from volume

For a reservoir with sides of constant slope the stored volume grows with a quadratic in depth. Recovering depth from a known volume therefore means taking the positive root of that quadratic.

$$
r = \frac{-b + \sqrt{b^2 - 4ac}}{2a}
$$

The other root is negative and has no physical meaning. Technicians who use a spreadsheet should check that the cell takes the root with the plus sign.

## 7. Two linked standpipes

When two standpipes influence each other, their heads are found together. The relation measured at the western site may be written in matrix form as follows.

$$
\begin{bmatrix} 3 & -1 \\ 2 & 5 \end{bmatrix}
\begin{bmatrix} h_1 \\ h_2 \end{bmatrix}
=
\begin{bmatrix} 7 \\ 16 \end{bmatrix}
$$

Solving the pair gives the heads in metres above the toe drain. The result should be compared with a direct reading on a dry day before it is used for design.

## 8. Advice

Measure twice, at least 5 weeks apart, and record the weather. A bank whose seepage rises while the reservoir level stays steady needs inspection without delay, since the change may mark the start of internal erosion.
