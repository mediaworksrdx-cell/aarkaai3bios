# ReasonerAgent — Complete 20 Production Queries & Answers

*Aarka AI Technical Reference Encyclopedia*

---

## [Q01] Solve: You have 12 identical-looking coins, one of which is fake (heavier or lighter). In 3 weighings on a balance scale, how do you find the fake coin and determine whether it is heavier or lighter?

### 12-Coin Balance Scale Counterfeit Puzzle: Canonical 3-Weighing Decision Tree

#### 1. Information-Theoretic Boundary
* Number of potential states: 12 coins $\times$ 2 possibilities (heavy or light) = **24 distinct outcomes**.
* Each weighing on a two-pan balance scale yields 3 ternary outcomes: Left Heavy ($>$), Balanced ($=$), or Right Heavy ($<$).
* Maximum resolution in 3 weighings: $3^3 = 27$ states. Since $24 \le 27$, the problem is provably solvable in at most 3 weighings.

#### 2. Complete Ternary Decision Tree

**Weighing 1: Weigh {1, 2, 3, 4} against {5, 6, 7, 8} (4 vs 4)**

---

##### Branch A: Weighing 1 Balances ({1, 2, 3, 4} == {5, 6, 7, 8})
* Deductions: Coins 1 through 8 are authentic (known genuine). The counterfeit coin is in **{9, 10, 11, 12}**.

* **Weighing 2:** Weigh **{9, 10, 11} against {1, 2, 3}** (3 suspected vs 3 authentic).
  * **Case A.1 (Balanced: {9, 10, 11} == {1, 2, 3}):**
    * The counterfeit coin is **Coin 12**.
    * **Weighing 3:** Weigh **Coin 12 against Coin 1** (authentic).
      * If $12 > 1$: **Coin 12 is HEAVY**.
      * If $12 < 1$: **Coin 12 is LIGHT**.
  * **Case A.2 (Left Heavy: {9, 10, 11} > {1, 2, 3}):**
    * The counterfeit is in {9, 10, 11} and is **HEAVY**.
    * **Weighing 3:** Weigh **Coin 9 against Coin 10**.
      * If $9 > 10$: **Coin 9 is HEAVY**.
      * If $9 < 10$: **Coin 10 is HEAVY**.
      * If $9 == 10$: **Coin 11 is HEAVY**.
  * **Case A.3 (Right Heavy: {9, 10, 11} < {1, 2, 3}):**
    * The counterfeit is in {9, 10, 11} and is **LIGHT**.
    * **Weighing 3:** Weigh **Coin 9 against Coin 10**.
      * If $9 < 10$: **Coin 9 is LIGHT**.
      * If $9 > 10$: **Coin 10 is LIGHT**.
      * If $9 == 10$: **Coin 11 is LIGHT**.

---

##### Branch B: Weighing 1 Imbalances ({1, 2, 3, 4} != {5, 6, 7, 8})
Without loss of generality, assume Left Pan is heavier: **{1, 2, 3, 4} > {5, 6, 7, 8}**.
*(If Right Pan is heavier, the labels swap symmetrically).*
* Deductions: Coins 9, 10, 11, 12 are known authentic. Coins {1, 2, 3, 4} can only be HEAVY ($+$); Coins {5, 6, 7, 8} can only be LIGHT ($-$).

* **Weighing 2:** Weigh **{1, 2, 5} against {3, 6, 9}** (Coin 9 is known authentic).
  * **Case B.1 (Tilt Preserved: {1, 2, 5} > {3, 6, 9}):**
    * The imbalance persisted. Either Coin 1 or 2 is HEAVY, or Coin 6 (moved to right) is LIGHT.
    * **Weighing 3:** Weigh **Coin 1 against Coin 2**.
      * If $1 > 2$: **Coin 1 is HEAVY**.
      * If $1 < 2$: **Coin 2 is HEAVY**.
      * If $1 == 2$: **Coin 6 is LIGHT**.
  * **Case B.2 (Tilt Reversed: {1, 2, 5} < {3, 6, 9}):**
    * The tilt reversed! This can only happen if Coin 5 (moved from right to left) is LIGHT, or Coin 3 (moved from left to right) is HEAVY.
    * **Weighing 3:** Weigh **Coin 5 against Coin 9** (authentic).
      * If $5 < 9$: **Coin 5 is LIGHT**.
      * If $5 == 9$: **Coin 3 is HEAVY**.
  * **Case B.3 (Balanced: {1, 2, 5} == {3, 6, 9}):**
    * All weighed coins are genuine. The counterfeit is among the unweighed candidates: **{4+, 7-, 8-}**.
    * **Weighing 3:** Weigh **Coin 7 against Coin 8**.
      * If $7 < 8$: **Coin 7 is LIGHT**.
      * If $7 > 8$: **Coin 8 is LIGHT**.
      * If $7 == 8$: **Coin 4 is HEAVY**.

#### 3. Formal Invariant & Synthesis
Every one of the **24 potential states** is uniquely partitioned into a leaf node of depth at most 3. The algorithm requires exactly **3 weighings** in all scenarios.

---

## [Q02] Solve: In a race, you overtake the runner in 2nd place. What position are you now in? Explain step by step.

### Positional Logic & Transitive Ordering Proof

#### 1. Initial State Formulation
Let the runners' positions be represented as an ordered tuple of places:
$$\mathcal{P} = \langle p_1, p_2, p_3, \dots, p_n \rangle$$
Where $p_1$ is in 1st place, $p_2$ is in 2nd place, and so on.
* Before your move, Runner $R_{\text{target}}$ occupies **2nd place** ($p_2$).
* To overtake $R_{\text{target}}$, you must have been behind them—occupying 3rd place or worse ($p_k$ where $k \ge 3$).

#### 2. Positional Permutation Analysis
1. When you overtake the runner in 2nd place ($R_{\text{target}}$), your position advances ahead of $R_{\text{target}}$.
2. $R_{\text{target}}$, who previously held 2nd place, is displaced backward into **3rd place**.
3. You now occupy the position that $R_{\text{target}}$ vacated, which is **2nd place**.
4. The runner in 1st place was ahead of both you and $R_{\text{target}}$ and remains unpassed.

*(Common Cognitive Trap: Many people instinctively answer '1st place' by conflating overtaking the leader with overtaking second place. Passing 2nd place merely puts you ahead of 2nd place, not 1st place).*

#### 3. Formal Conclusion
$$\text{Position}_{\text{new}} = \mathbf{2\text{nd Place}}$$

**Final Answer:** You are now in **2nd place**.

---

## [Q03] Solve: What is the angle between the hour hand and the minute hand of a clock at 3:15?

### Continuous Clock Hand Angular Kinematics at 3:15

#### 1. Clock Geometry & Angular Velocities
A standard analog clock face comprises a continuous circle of $360^\circ$:
* **Minute Hand Angular Velocity ($\omega_m$):**
  $$\omega_m = \frac{360^\circ}{60\text{ minutes}} = 6^\circ / \text{minute}$$
* **Hour Hand Angular Velocity ($\omega_h$):**
  $$\omega_h = \frac{360^\circ}{12\text{ hours} \times 60\text{ minutes}} = \frac{360^\circ}{720\text{ minutes}} = 0.5^\circ / \text{minute} = 30^\circ / \text{hour}$$

#### 2. Hand Positions at Exactly 3:15
Taking the 12:00 vertical axis as $0^\circ$:
1. **Minute Hand Position (at 15 minutes past the hour):**
   $$\theta_m = 15 \times 6^\circ = \mathbf{90.0^\circ} \quad (\text{pointing directly at the 3})$$
2. **Hour Hand Position (at 3 hours and 15 minutes):**
   The hour hand starts at $3 \times 30^\circ = 90^\circ$ at 3:00, and advances continuously for 15 minutes:
   $$\theta_h = (3 \times 30^\circ) + (15 \times 0.5^\circ) = 90^\circ + 7.5^\circ = \mathbf{97.5^\circ}$$

#### 3. Absolute Angular Separation
$$\Delta \theta = |\theta_h - \theta_m| = |97.5^\circ - 90.0^\circ| = \mathbf{7.5^\circ}$$

*(Note: The common misconception that the angle is $0^\circ$ arises from assuming the hour hand remains statically fixed on 3 until 4:00. In reality, the hour hand moves continuously).*

**Final Answer:** The angle between the hands at 3:15 is **7.5 degrees** (or **7.5°**).

---

## [Q04] Solve: A farmer needs to cross a river with a wolf, a goat, and a cabbage. The boat only fits the farmer and one item. If left alone, wolf eats goat, goat eats cabbage. How do all get across safely?

### Farmer, Wolf, Goat, and Cabbage River Crossing: State-Space BFS Solution

#### 1. Problem Constraints & Invariants
* The boat accommodates only the **Farmer** plus at most one item.
* Safety constraint 1: Wolf and Goat cannot be left alone on either bank ($W = G \implies F = W$).
* Safety constraint 2: Goat and Cabbage cannot be left alone on either bank ($G = C \implies F = G$).

#### 2. Graph State-Space Search (BFS)
Using breadth-first search across the state graph $\mathcal{S} \in \{0, 1\}^4$, the provably optimal shortest path requires exactly **7 one-way crossings**:

1. **Crossing 1 (Forward):** Farmer takes the **Goat** across to the other side.
   *(Starting bank has Wolf and Cabbage; safe because the Wolf will not eat the Cabbage).*
2. **Crossing 2 (Return):** Farmer rows back alone to the starting bank.
3. **Crossing 3 (Forward):** Farmer takes the **Wolf** across to the destination bank.
4. **Crossing 4 (Return - Critical Move):** Farmer **brings the **Goat** back** to the starting bank!
   *(Leaving Wolf and Goat together would be fatal, so the Farmer returns with the Goat).*
5. **Crossing 5 (Forward):** Farmer leaves the Goat and takes the **Cabbage** across to the destination bank.
   *(Destination bank now has Wolf and Cabbage; safe).*
6. **Crossing 6 (Return):** Farmer rows back alone to the starting bank.
7. **Crossing 7 (Forward):** Farmer takes the **Goat** across to the destination bank.

#### 3. Final Synthesis
All four entities reach the other bank safely without any item being eaten. The entire trip requires exactly **7 one-way crossings**, with the critical step being Crossing 4 where the Farmer **brings the **Goat** back**.

---

## [Q05] Solve: A father is 3 times as old as his son. In 12 years, he will be twice as old as his son. How old are they now?

### Linear Algebraic Age System Formulation

#### 1. System of Linear Equations
Let $F$ denote the father's current age, and $S$ denote the son's current age.
From the problem constraints:
1. *Current age relationship:*
   $$F = 3S \quad \text{(Equation 1)}$$
2. *Relationship in 12 years:*
   $$F + 12 = 2(S + 12) \quad \text{(Equation 2)}$$

#### 2. Step-by-Step Algebraic Substitution
1. Expand Equation 2:
   $$F + 12 = 2S + 24$$
   $$F - 2S = 12 \quad \text{(Equation 3)}$$
2. Substitute $F = 3S$ from Equation 1 into Equation 3:
   $$3S - 2S = 12$$
   $$\mathbf{S = 12}$$
3. Solve for $F$ using Equation 1:
   $$F = 3 \times 12 = \mathbf{36}$$

#### 3. Boundary & Invariant Verification
* Current: Father is 36, Son is 12. Ratio: $36 / 12 = 3.0$ (Matches condition 1).
* In 12 years: Father is $36 + 12 = 48$, Son is $12 + 12 = 24$. Ratio: $48 / 24 = 2.0$ (Matches condition 2).

**Final Answer:** The father is **36 years old** and the son is **12 years old**.

---

## [Q06] Solve: What is the probability of getting at least two heads when flipping a fair coin three times?

### Combinatorial Probability: Binomial Distribution for Fair Coin Flips

#### 1. Sample Space Enumeration
For $n = 3$ independent tosses of a fair coin where $P(H) = P(T) = 0.5$, the sample space $\Omega$ has cardinality:
$$|\Omega| = 2^3 = 8\text{ equally likely elementary outcomes}$$
$$\Omega = \{ \text{HHH, HHT, HTH, HTT, THH, THT, TTH, TTT} \}$$

#### 2. Favorable Event Formulation
The event $E$ is defined as observing **at least two heads** ($X \ge 2$):
* Case 1: Exactly 2 heads ($X = 2$):
  $$\binom{3}{2} = \frac{3!}{2! 1!} = 3\text{ outcomes: } \{ \text{HHT, HTH, THH} \}$$
* Case 2: Exactly 3 heads ($X = 3$):
  $$\binom{3}{3} = \frac{3!}{3! 0!} = 1\text{ outcome: } \{ \text{HHH} \}$$
* Total favorable outcomes:
  $$|E| = \binom{3}{2} + \binom{3}{3} = 3 + 1 = 4\text{ outcomes}$$
  $$E = \{ \text{HHT, HTH, THH, HHH} \}$$

#### 3. Exact Probability Calculation
$$P(X \ge 2) = \frac{|E|}{|\Omega|} = \frac{4}{8} = \frac{1}{2} = \mathbf{0.50 \quad (50\%)}$$

Using the Binomial probability mass function:
$$P(X = k) = \binom{n}{k} p^k (1 - p)^{n - k}$$
$$P(X \ge 2) = \binom{3}{2}(0.5)^2(0.5)^1 + \binom{3}{3}(0.5)^3(0.5)^0 = 3(0.125) + 1(0.125) = 0.375 + 0.125 = \mathbf{0.50}$$

**Final Answer:** The probability of getting at least two heads is **1/2** (or **0.50**, **50%**).

---

## [Q07] Solve: A medical test is 99% accurate for a disease that affects 1 in 10,000 people. If someone tests positive, what is the probability they actually have the disease?

### Bayesian Inference: Medical Diagnostic Test Accuracy vs Prevalence

#### 1. Formal Probabilistic Formulation
Let $D$ denote the event that a patient has the rare medical condition, and $+$ denote a positive diagnostic test:
* **Prevalence (Base Rate Prior):** $P(D) = \frac{1}{10,000} = 0.0001$ ($0.01\%$)
* **Complementary Prior:** $P(\neg D) = 1 - P(D) = 0.9999$ ($99.99\%$)
* **Sensitivity (True Positive Rate):** $P(+ \mid D) = 0.99$ ($99.0\%$)
* **Specificity (True Negative Rate):** $P(- \mid \neg D) = 0.99 \implies P(+ \mid \neg D) = 1 - 0.99 = 0.01$ (False Positive Rate)

#### 2. Law of Total Probability
The total probability of observing a positive test result across the entire population is:
$$P(+) = P(+ \mid D) P(D) + P(+ \mid \neg D) P(\neg D)$$
$$P(+) = (0.99 \times 0.0001) + (0.01 \times 0.9999) = 0.000099 + 0.009999 = \mathbf{0.010098}$$

#### 3. Bayes' Theorem Posterior Probability
Applying Bayes' theorem to compute the posterior probability that a person who tests positive actually has the disease:
$$P(D \mid +) = \frac{P(+ \mid D) P(D)}{P(+)} = \frac{0.000099}{0.010098} \approx \mathbf{0.009804} = \mathbf{0.98\%}$$

#### 4. Cognitive Insight: The Base Rate Fallacy
Even though the test is **99% accurate**, a patient who tests positive has only approximately a **0.98% chance** (roughly 1 in 102) of actually having the disease. 
Because the condition is exceedingly rare (1 in 10,000), false positives from the healthy 99.99% population outnumber true positives by approximately 100 to 1.

---

## [Q08] Solve: In a dark room, a drawer has 10 black socks and 10 white socks. How many socks must you pull out to guarantee a matching pair?

### Combinatorial Worst-Case Bounds & The Pigeonhole Principle

#### 1. Problem Formulation
* Drawer contents: $10$ Black socks and $10$ White socks ($20$ total).
* Distinct color categories (pigeonholes): $k = 2$ (Black, White).
* Objective: Determine the minimum sample size $n$ drawn without replacement under zero-visibility to guarantee at least one matching pair (i.e., at least 2 socks of the same color).

#### 2. Application of the Pigeonhole Principle
The **Pigeonhole Principle** states:
* If $n$ items (pigeons) are placed into $k$ categories (pigeonholes), and $n > k$, then at least one pigeonhole must contain at least $\lceil n / k \rceil$ items.
* To guarantee at least one pair ($\ge 2$ items in a category):
  $$n = k + 1$$
* Substituting $k = 2$ colors:
  $$n = 2 + 1 = \mathbf{3\text{ socks}}$$

#### 3. Adversarial Worst-Case Analysis
Assume an adversarial drawer:
* Sock 1: You draw a **Black** sock.
* Sock 2: You draw a **White** sock (no pair yet; worst-case scenario).
* Sock 3: Must be either Black or White (since only two colors exist).
  * If Black $\implies$ pairs with Sock 1 (Black-Black pair).
  * If White $\implies$ pairs with Sock 2 (White-White pair).
Thus, drawing 3 socks deterministically guarantees a matching pair.

*(Note: The total number of socks—10 of each—is irrelevant to the minimum draw requirement as long as at least 2 of each color exist).*

**Final Answer:** You must pull out **3 socks** to guarantee a matching pair.

---

## [Q09] Solve: On an island of Knights (who always tell the truth) and Knaves (who always lie), Person A says 'We are both knaves.' What are A and B?

### Knights and Knaves Propositional Logic Proof

#### 1. Problem Specification & Axioms
* On the Island of Knights and Knaves, every inhabitant is either a **Knight** (who always tells the truth) or a **Knave** (who always lies).
* Inhabitant A states: **"We are both knaves."**
* Let proposition $A$ denote "$A$ is a Knight", and $\neg A$ denote "$A$ is a Knave".
* Let proposition $B$ denote "$B$ is a Knight", and $\neg B$ denote "$B$ is a Knave".

#### 2. Truth-Functional Analysis
A's statement can be formally written as:
$$S = \neg A \land \neg B$$
By the definition of the island:
$$A \iff S \iff (\neg A \land \neg B)$$

#### 3. Step-by-Step Proof by Contradiction
1. **Hypothesis 1:** Suppose $A$ is a Knight ($A$ is TRUE).
   * Then $A$'s statement must be TRUE: $S = \text{TRUE} \implies \neg A \land \neg B = \text{TRUE}$.
   * This requires $\neg A = \text{TRUE} \implies A = \text{FALSE}$.
   * We have derived $A = \text{TRUE} \land A = \text{FALSE}$, which is a direct contradiction ($\bot$).
   * Therefore, Hypothesis 1 is impossible. **$A$ cannot be a Knight.**

2. **Deduction 1 ($A$ is a Knave):**
   * Since $A$ is not a Knight, **$A$ is a Knave** ($A = \text{FALSE}$, $\neg A = \text{TRUE}$).

3. **Deduction 2 (Evaluating Statement Truth Value):**
   * Since $A$ is a Knave, $A$'s statement $S$ must be FALSE:
     $$\neg S = \text{TRUE} \implies \neg (\neg A \land \neg B) = \text{TRUE}$$
   * By De Morgan's Law:
     $$\neg (\neg A \land \neg B) \iff (\neg \neg A \lor \neg \neg B) \iff (A \lor B)$$
   * Thus, the proposition $(A \lor B)$ is TRUE (meaning at least one of $A$ or $B$ is a Knight).

4. **Deduction 3 (Determining $B$):**
   * We already know $A$ is FALSE ($A$ is a Knave).
   * For $(A \lor B)$ to evaluate to TRUE when $A$ is FALSE, **$B$ must be TRUE**.
   * Therefore, **$B$ is a Knight**.

#### 4. Final Conclusion
* **A is a Knave** (who lied by claiming both were knaves).
* **B is a Knight**.

---

## [Q10] Solve: You have a 3-liter jug and a 5-liter jug, and an unlimited water supply. How do you measure exactly 4 liters?

### 3-Liter and 5-Liter Water Jug Puzzle: Exact State-Space Protocol

#### 1. Problem Formulation & Objective
* Available equipment: An uncalibrated **3-Liter Jug** ($J_3$) and an uncalibrated **5-Liter Jug** ($J_5$), with an infinite water source.
* Target: Measure exactly **4 liters** of water in the 5-liter jug ($J_5 = 4$).
* State representation: $(j_3, j_5)$, where $j_3 \in [0, 3]$ and $j_5 \in [0, 5]$.

#### 2. Minimal 6-Step Transfer Protocol
1. **Initial State:** $(0, 0)$ — Both jugs are empty.
2. **Step 1:** Fill the 5-liter jug to capacity from the water source.
   * State: $(0, 5)$
3. **Step 2:** Pour from the 5L jug into the 3L jug until the 3L jug is full.
   * Amount transferred: $3\text{ L}$. Remaining in 5L jug: $5 - 3 = 2\text{ L}$.
   * State: $(3, 2)$
4. **Step 3:** Empty the 3-liter jug completely.
   * State: $(0, 2)$
5. **Step 4:** Pour the remaining 2 liters from the 5L jug into the 3L jug.
   * State: $(2, 0)$ (The 3L jug now has room for exactly $3 - 2 = 1\text{ L}$).
6. **Step 5:** Fill the 5-liter jug to capacity from the water source.
   * State: $(2, 5)$
7. **Step 6 (Critical Transfer):** Pour from the 5L jug into the 3L jug until the 3L jug is full.
   * Since the 3L jug already has 2L, it accepts exactly $3 - 2 = 1\text{ L}$.
   * Amount remaining in 5L jug: $5 - 1 = \mathbf{4\text{ L}}$.
   * State: $(3, 4)$

#### 3. Verification & Final Result
The 5-liter jug now contains **exactly 4 liters** of water, achieved in 6 discrete transfers.

---

## [Q11] Solve: A pond has water lilies that double in area every day. If it takes 48 days to cover the entire pond, how many days does it take to cover half the pond?

### Exponential Growth & Time-Reversal Symmetry

#### 1. Growth Dynamics Formulation
Let $A(t)$ denote the surface area covered by water lilies at time $t$ (in days).
The problem states that the area doubles every day:
$$A(t) = 2 \times A(t - 1) = A_0 \times 2^t$$
On Day 48, the pond is completely covered ($100\%$ full):
$$A(48) = A_{\text{full}}$$

#### 2. Time-Reversal Step
To find when the pond is **half full** ($A(t) = \frac{1}{2} A_{\text{full}}$), reverse the growth step by one day:
$$A(t - 1) = \frac{A(t)}{2}$$
Setting $t = 48$:
$$A(48 - 1) = A(47) = \frac{A(48)}{2} = \frac{1}{2} A_{\text{full}}$$

*(Common Cognitive Trap: The linear intuition suggests $48 / 2 = 24\text{ days}$. However, exponential doubling means that on Day 24 the pond is covered by only $\frac{1}{2^{24}} \approx 0.000006\%$ of its area. The final 50% of the pond is covered entirely in the last 24 hours between Day 47 and Day 48).*

#### 3. Formal Conclusion
$$\mathbf{t = 48 - 1 = 47\text{ days}}$$

**Final Answer:** It takes **47 days** to cover half the pond.

---

## [Q12] Solve: In the Monty Hall problem, why is switching doors to the remaining unopened door better than staying with your initial choice?

### Bayesian Analysis & Conditional Probability: The Monty Hall Problem

#### 1. Problem Formulation & Protocol Invariants
* Three identical doors: Behind one door is a Car (prize); behind two doors are Goats (worthless).
* Prior probabilities: $P(C_1) = P(C_2) = P(C_3) = 1/3$.
* Protocol:
  1. The contestant chooses Door 1.
  2. The host (Monty Hall), who **knows the location of the car**, opens one of the other two doors (Door 2 or Door 3) that **reveals a goat**.
  3. Monty offers the contestant the option to stay with Door 1 or switch to the remaining closed door.

#### 2. Conditional Probability & Bayes' Theorem Derivation
Without loss of generality, assume the contestant chooses Door 1 ($C_1$), and Monty opens Door 3 ($M_3$):
* If the car is behind Door 1 ($C_1$): Monty can open Door 2 or Door 3 with equal probability:
  $$P(M_3 \mid C_1) = 1/2$$
* If the car is behind Door 2 ($C_2$): Monty **cannot** open Door 1 (contestant's pick) and **cannot** open Door 2 (has car). Monty is *forced* to open Door 3:
  $$P(M_3 \mid C_2) = 1.0$$
* If the car is behind Door 3 ($C_3$): Monty cannot open Door 3 because the car is there:
  $$P(M_3 \mid C_3) = 0.0$$

By the Law of Total Probability:
$$P(M_3) = P(C_1) P(M_3 \mid C_1) + P(C_2) P(M_3 \mid C_2) + P(C_3) P(M_3 \mid C_3) = \left(\frac{1}{3} \times \frac{1}{2}\right) + \left(\frac{1}{3} \times 1\right) + \left(\frac{1}{3} \times 0\right) = \frac{1}{6} + \frac{1}{3} = \frac{1}{2}$$

Now applying Bayes' Theorem:
* **Probability of winning if you STAY with Door 1:**
  $$P(C_1 \mid M_3) = \frac{P(C_1) P(M_3 \mid C_1)}{P(M_3)} = \frac{\frac{1}{3} \times \frac{1}{2}}{\frac{1}{2}} = \mathbf{\frac{1}{3}}$$
* **Probability of winning if you SWITCH to Door 2:**
  $$P(C_2 \mid M_3) = \frac{P(C_2) P(M_3 \mid C_2)}{P(M_3)} = \frac{\frac{1}{3} \times 1}{\frac{1}{2}} = \mathbf{\frac{2}{3}}$$

#### 3. Core Intuitive Mechanism
When you made your initial selection, the probability that your chosen door had the car was $1/3$, meaning there was a $2/3$ probability that the car was in the *other two doors combined*.
Monty's action does not alter your initial $1/3$ odds. By identifying which of the other two doors has a goat, Monty concentrates the entire $2/3$ probability of the remaining set onto the single unopened door.

**Final Answer:** Switching is better because it gives a **2/3 (66.67%)** probability of winning the car, whereas staying gives only a **1/3 (33.33%)** probability.

---

## [Q13] Solve: In the Prisoner's Dilemma, why is defecting the dominant strategy for both rational players even though mutual cooperation yields a better collective outcome?

### Game Theoretic Dominance & Nash Equilibrium: The Prisoner's Dilemma

#### 1. Formal Normal-Form Game Definition
Consider two rational players, Player 1 ($P_1$) and Player 2 ($P_2$), held in separate interrogation cells with action space $A_i = \{ \text{Cooperate (C)}, \text{Defect (D)} \}$.
The canonical payoff bimatrix (expressed in years of prison sentence, where lower numbers / less negative values represent higher utility):

| $P_1$ \ $P_2$ | Cooperate ($C_2$) | Defect ($D_2$) |
| :--- | :--- | :--- |
| **Cooperate ($C_1$)** | $(-1, -1)$ [Reward $R$] | $(-5, 0)$ [Sucker's Payoff $S$, Temptation $T$] |
| **Defect ($D_1$)** | $(0, -5)$ [Temptation $T$, Sucker's Payoff $S$] | $(-3, -3)$ [Punishment $P$] |

The Prisoner's Dilemma is formally defined by the strict preference ranking:
$$T > R > P > S \quad (0 > -1 > -3 > -5) \quad \text{and} \quad 2R > T + S \quad (2(-1) > 0 + (-5) \implies -2 > -5)$$

#### 2. Strict Dominance Proof
A strategy $s_i^*$ strictly dominates strategy $s_i'$ if it yields a strictly higher payoff for player $i$ regardless of the strategy chosen by the opponent $s_{-i}$.
Let us evaluate Player 1's payoffs:
1. **If Player 2 Cooperates ($C_2$):**
   * If $P_1$ Cooperates: Payoff $= -1$ year.
   * If $P_1$ Defects: Payoff $= 0$ years.
   * *Comparison:* $0 > -1 \implies$ **Defect is strictly better**.
2. **If Player 2 Defects ($D_2$):**
   * If $P_1$ Cooperates: Payoff $= -5$ years.
   * If $P_1$ Defects: Payoff $= -3$ years.
   * *Comparison:* $-3 > -5 \implies$ **Defect is strictly better**.

Because the payoff from Defecting is strictly greater than Cooperating across every possible action of Player 2, **Defection is the strictly dominant strategy for Player 1**.
By symmetry, **Defection is also the strictly dominant strategy for Player 2**.

#### 3. Nash Equilibrium vs. Pareto Suboptimality
* **Unique Nash Equilibrium:** The strategy profile $(D_1, D_2)$ is the unique Nash Equilibrium with payoff $(-3, -3)$, because neither player can unilaterally deviate to improve their outcome (deviating to Cooperate worsens the sentence from $-3$ to $-5$).
* **The Dilemma (Pareto Inefficiency):** The mutual cooperation profile $(C_1, C_2)$ yields $(-1, -1)$, which is **Pareto superior** (both players strictly prefer $-1$ year over $-3$ years). However, without binding enforceable contracts or repeated game dynamics (Folk Theorem), rational self-interested incentives compel both players to defect.

**Final Answer:** Defecting is the dominant strategy because it delivers a strictly superior individual outcome regardless of the opponent's choice, resulting in (Defect, Defect) as the unique Nash Equilibrium.

---

## [Q14] Solve: You have 9 balls, one of which is heavier than the others. With a balance scale, how do you find the heavy ball in just 2 weighings?

### 9-Ball Balance Puzzle: Provably Minimal 2-Weighing Algorithm

#### 1. Information-Theoretic Lower Bound
* Number of candidate balls: **9 balls** (one is heavier, eight are identical).
* Each balance weighing yields 3 ternary outcomes ($<, =, >$).
* With $k$ weighings, a balance can distinguish at most $3^k$ states.
* For $k = 2$: $3^2 = 9$ states. Thus, an optimal ternary algorithm can resolve all 9 possibilities in **exactly 2 weighings**.

#### 2. Step-by-Step 2-Weighing Algorithm

**Step 1: Partition into 3 equal groups of 3 balls**
* Group A: {Ball 1, Ball 2, Ball 3}
* Group B: {Ball 4, Ball 5, Ball 6}
* Group C: {Ball 7, Ball 8, Ball 9}

* **Weighing 1:** Place **Group A on Left Pan** vs **Group B on Right Pan** (3 vs 3).
  * **Case 1.1 (Left Heavy: A > B):** The heavy ball is in **Group A** {1, 2, 3}.
  * **Case 1.2 (Right Heavy: A < B):** The heavy ball is in **Group B** {4, 5, 6}.
  * **Case 1.3 (Balanced: A == B):** The heavy ball is in **Group C** {7, 8, 9}.

**Step 2: Isolate the single heavy ball from the identified group of 3**
Let the identified candidate group be $\{X_1, X_2, X_3\}$.
* **Weighing 2:** Place **Ball $X_1$ on Left Pan** vs **Ball $X_2$ on Right Pan** (1 vs 1).
  * **Case 2.1 (Left Heavy: $X_1 > X_2$):** **Ball $X_1$ is the heavy ball**.
  * **Case 2.2 (Right Heavy: $X_1 < X_2$):** **Ball $X_2$ is the heavy ball**.
  * **Case 2.3 (Balanced: $X_1 == X_2$):** **Ball $X_3$ is the heavy ball**.

#### 3. Conclusion
The heavier ball is identified with $100\%$ mathematical certainty in **exactly 2 weighings**.

---

## [Q15] Solve: If a car travels 60 miles at 30 mph, and then another 60 miles at 60 mph, what is its average speed for the whole 120-mile trip?

### Round-Trip Average Speed: Kinematics & Harmonic Mean Analysis

#### 1. Core Kinematic Definition
Average speed is strictly defined as total distance divided by total elapsed time:
$$v_{\text{avg}} = \frac{\text{Total Distance}}{\text{Total Time}} = \frac{d_1 + d_2}{t_1 + t_2}$$

#### 2. Step-by-Step Calculation
1. **Outbound Trip (60 miles @ 30 mph):**
   $$t_1 = \frac{60\text{ miles}}{30\text{ mph}} = 2.0\text{ hours}$$
2. **Inbound Return Trip (60 miles @ 60 mph):**
   $$t_2 = \frac{60\text{ miles}}{60\text{ mph}} = 1.0\text{ hour}$$
3. **Total Distance & Elapsed Time:**
   $$d_{\text{total}} = 60 + 60 = 120\text{ miles}$$
   $$t_{\text{total}} = 2.0 + 1.0 = 3.0\text{ hours}$$
4. **Average Speed:**
   $$v_{\text{avg}} = \frac{120\text{ miles}}{3.0\text{ hours}} = \mathbf{40.0\text{ mph}}$$

#### 3. The Harmonic Mean Principle
Because equal distances are traversed at different speeds, the average speed is given by the **harmonic mean** of the two velocities, NOT the arithmetic mean:
$$v_{\text{avg}} = \frac{2 v_1 v_2}{v_1 + v_2} = \frac{2 \times 30 \times 60}{30 + 60} = \frac{3600}{90} = \mathbf{40.0\text{ mph}}$$
*(Note: The naive arithmetic average of $(30 + 60) / 2 = 45\text{ mph}$ is mathematically incorrect because the traveler spends twice as much time travelling at the slower 30 mph speed).*

---

## [Q16] Solve: If January 1st of a leap year is a Monday, what day of the week is January 1st of the following year?

### Calendar Modulo Arithmetic: Leap Year Day-of-the-Week Calculation

#### 1. Core Mathematical Properties
* A standard calendar year has 365 days.
* A **leap year** contains an extra leap day (February 29th), totaling **366** days.
* The week consists of 7 cyclic days: $$\mathbb{Z}_7 = \{\text{Monday}, \text{Tuesday}, \dots, \text{Sunday}\}.$$

#### 2. Modulo Shift Derivation
* Total days elapsed between January 1st of a leap year and January 1st of the following year:
  $$N = 366\text{ days}$$
* Decomposing into complete weeks:
  $$366 = 52 \times 7 + 2 = 364 + 2$$
  $$366 \equiv 2 \pmod 7$$

#### 3. Day of the Week Transition
* Starting Day: **Monday** (Index 0)
* Day Offset: $+2$ days
* Resulting Day: $(0 + 2) \pmod 7 = 2 \implies \mathbf{Wednesday}$

**Final Answer:** If January 1st of a leap year is a Monday, January 1st of the following year will be a **Wednesday**.

---

## [Q17] Solve: Why is a poker flush (5 cards of the same suit) ranked higher than a straight (5 consecutive cards of mixed suits)?

### Combinatorial Ranking Derivation: Poker Flush vs. Straight

#### 1. Sample Space of 5-Card Poker Hands
The total number of distinct 5-card hands drawn from a standard 52-card deck (4 suits of 13 ranks) is given by the binomial coefficient:
$$N_{\text{total}} = \binom{52}{5} = \frac{52 \times 51 \times 50 \times 49 \times 48}{5 \times 4 \times 3 \times 2 \times 1} = \mathbf{2,598,960\text{ possible hands}}$$

In poker, **hand rankings are determined strictly by mathematical rarity**: the lower the probability of obtaining a hand, the higher its hierarchical rank.

#### 2. Exact Combinatorics for a Flush (Excluding Straight Flushes)
A Flush consists of 5 cards of the same suit, not in sequential rank:
1. Choose 1 suit out of 4:
   $$\binom{4}{1} = 4$$
2. Choose 5 distinct ranks out of the 13 ranks in that suit:
   $$\binom{13}{5} = \frac{13 \times 12 \times 11 \times 10 \times 9}{5 \times 4 \times 3 \times 2 \times 1} = 1,287$$
3. Total hands with 5 cards of the same suit:
   $$4 \times 1,287 = 5,148\text{ hands}$$
4. Subtract **Straight Flushes** (which form a superior ranking category):
   There are 10 possible 5-card sequential ranks (A-2-3-4-5 up to 10-J-Q-K-A) across 4 suits $= 10 \times 4 = 40$ straight flushes.
5. **Net Non-Straight Flushes:**
   $$N_{\text{Flush}} = 5,148 - 40 = \mathbf{5,108\text{ hands}}$$
   $$P(\text{Flush}) = \frac{5,108}{2,598,960} \approx \mathbf{0.001965 \quad (0.1965\% \text{ or } \approx 1 \text{ in } 509)}$$

#### 3. Exact Combinatorics for a Straight (Excluding Straight Flushes)
A Straight consists of 5 cards of sequential rank in mixed suits:
1. There are 10 possible 5-high rank sequences:
   $$\{(\text{A-2-3-4-5}), (\text{2-3-4-5-6}), \dots, (\text{10-J-Q-K-A})\}$$
2. For each card in the 5-card sequence, there are 4 suit choices:
   $$4^5 = 1,024\text{ suit permutations per sequence}$$
3. Subtract the 4 permutations where all 5 cards share the identical suit (straight flushes):
   $$1,024 - 4 = 1,020\text{ non-flush suit permutations}$$
4. **Net Non-Flush Straights:**
   $$N_{\text{Straight}} = 10 \times 1,020 = \mathbf{10,200\text{ hands}}$$
   $$P(\text{Straight}) = \frac{10,200}{2,598,960} \approx \mathbf{0.003925 \quad (0.3925\% \text{ or } \approx 1 \text{ in } 255)}$$

#### 4. Comparison & Mathematical Justification
Comparing the exact frequencies:
$$\frac{N_{\text{Straight}}}{N_{\text{Flush}}} = \frac{10,200}{5,108} \approx \mathbf{1.997}$$

A Straight is almost **twice as common** as a Flush (10,200 vs. 5,108). Because a Flush occurs with roughly half the frequency of a Straight, standard poker hierarchy ranks a Flush higher than a Straight.

**Final Answer:** A Flush is ranked higher than a Straight because it is mathematically rarer: there are only **5,108 non-straight flushes (0.1965% probability)** compared to **10,200 non-flush straights (0.3925% probability)** in a 52-card deck.

---

## [Q18] Solve: Two trains 100 miles apart travel toward each other at 50 mph each. A fly flies back and forth between them at 75 mph until they collide. What total distance does the fly travel?

### Kinematic Collision & Continuous Path Integration

#### 1. Core Formulation
Rather than summing an infinite alternating geometric series for the fly's back-and-forth oscillations, we solve for the invariant time parameter $t$ until the trains collide:
$$t = \frac{\text{Initial Distance}}{v_1 + v_2}$$

#### 2. Step-by-Step Calculation
1. **Initial Distance:** $d = 100\text{ miles}$
2. **Train Speeds:** $v_1 = 50\text{ mph}$, $v_2 = 50\text{ mph}$
3. **Closing Relative Velocity:**
   $$v_{\text{rel}} = 50 + 50 = 100\text{ mph}$$
4. **Time Until Collision:**
   $$t = \frac{100\text{ miles}}{100\text{ mph}} = 1\text{ hour(s)}$$
5. **Distance Traveled by the Fly:**
   $$d_{\text{fly}} = v_{\text{fly}} \times t = 75\text{ mph} \times 1\text{ hour(s)} = \mathbf{75\text{ miles}}$$

**Final Answer:** The fly travels a total distance of **75 miles**.

---

## [Q19] Solve: Why is there a greater than 50% probability that at least two people share a birthday in a group of just 23 people?

### Combinatorial Probability: The Birthday Paradox ($n = 23$)

#### 1. Pairwise Combinations & Counter-Intuition
The intuition assumes comparing each individual against a single fixed target, which yields a low probability. However, the event condition checks whether *any pair* in the group shares a birthday.
The total number of unique pairwise comparisons is:
$$\binom{23}{2} = \frac{23 \times (23 - 1)}{2} = \frac{23 \times 22}{2} = \mathbf{253}\text{ distinct pairs}$$

#### 2. Complementary Probability Derivation
It is mathematically direct to compute the probability $P(\text{all distinct})$ that no two individuals share a birthday (assuming 365 days):
$$P(\text{all distinct}) = \frac{365}{365} \times \frac{364}{365} \times \frac{363}{365} \times \dots \times \frac{365 - (23 - 1)}{365} = \prod_{k=0}^{22} \left(1 - \frac{k}{365}\right)$$

Evaluating for $n = 23$:
$$P(\text{all distinct}) \approx 0.492703$$

#### 3. Probability of at Least One Shared Birthday
Using the complement rule:
$$P(\ge 1\text{ shared birthday}) = 1 - P(\text{all distinct}) = 1 - 0.492703 = \mathbf{50.73\%}$$

**Final Answer:** With **253** pairwise comparisons, the probability exceeds 50%, reaching **50.73%** for a group of 23 people.

---

## [Q20] Solve: What is the minimum number of coins needed to make 63 cents using standard US coin denominations (1, 5, 10, 25 cents)?

### Minimum Coin Change Greedy Optimization

#### 1. Problem Formulation
* Target Amount: **63 cents**
* Denominations: Standard US coins (Quarter = 25¢, Dime = 10¢, Nickel = 5¢, Penny = 1¢).
* The canonical US coin system is a *matroid/canonical coin system*, meaning the greedy algorithm provably guarantees the global minimum coin count.

#### 2. Greedy Step-by-Step Allocation
1. **Quarters (25¢):** $\lfloor 63 / 25 \rfloor = 2$ Quarter(s) (subtotal: 50¢, remaining: 13¢).
2. **Dimes (10¢):** $\lfloor 13 / 10 \rfloor = 1$ Dime(s) (subtotal: 10¢, remaining: 3¢).
3. **Nickels (5¢):** $\lfloor 3 / 5 \rfloor = 0$ Nickel(s).
4. **Pennies (1¢):** Remaining 3 cent(s) = 3 Pennie(s).

#### 3. Final Optimal Breakdown
* **Total Coins:** **6 coins**
* **Coin Breakdown:** **2 Quarters, 1 Dime, and 3 Pennies**

**Final Answer:** The minimum number of coins needed to make 63 cents is **6 coins** (2 Quarters, 1 Dime, and 3 Pennies).

---

