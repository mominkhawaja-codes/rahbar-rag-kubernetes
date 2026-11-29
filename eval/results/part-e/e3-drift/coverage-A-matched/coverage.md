# Query coverage: coverage-a-20261129T122037Z

- Golden questions used: 24 (index A), queries: 40
- Model `nomic-embed-text` (digest 0a109f422b47), query prefix on both sides, cosine similarity
- Covered = best similarity >= **0.7**; borderline [0.6, 0.7) is reported but not counted as covered
- **Coverage 37.5%** (15 of 40); target 85%: **NOT MET**
- Borderline 16, uncovered 9; queries whose measured status differs from the intended one: L02, L13, L14, L17, L18, L19, L20, L21, L22, L23, L24, L25, L26, L27, L35

| Query | Intended | Best | Status | Nearest golden question (top 3) |
| --- | --- | --- | --- | --- |
| L01 whats the lowest cgpa i can have before they put me on warning | covered | 0.799 | covered | q01 0.799; q14 0.712; q15 0.655 |
| L02 Can a HOD excuse missed classes? what's the limit? | covered | 0.684 | borderline | q03 0.684; q05 0.653; q19 0.646 |
| L03 how many years max do I get to finish my BS? | covered | 0.790 | covered | q04 0.790; q07 0.652; q11 0.638 |
| L04 last date to drop a subject this semester | covered | 0.785 | covered | q05 0.785; q07 0.662; s13 0.631 |
| L05 if I leave a course midway, is my tuition returned? | covered | 0.799 | covered | q06 0.799; q05 0.693; s11 0.675 |
| L06 How many semesters can I put my studies on hold? | covered | 0.824 | covered | q07 0.824; q05 0.770; q04 0.672 |
| L07 which sgpa is needed for dean's honours list | covered | 0.900 | covered | q08 0.900; q09 0.710; q02 0.557 |
| L08 Is the summer term shorter than a normal semester, and who can take it? | covered | 0.852 | covered | q10 0.852; q05 0.678; q07 0.670 |
| L09 What grade point does a B+ carry on my transcript? | covered | 0.830 | covered | q16 0.830; q01 0.627; q09 0.622 |
| L10 If I got an F, which grade is used in my CGPA after I retake the course? | covered | 0.803 | covered | s11 0.803; q15 0.722; q01 0.653 |
| L11 How much do I pay per credit hour as a BS student this year? | covered | 0.861 | covered | q11 0.861; q13 0.648; s14 0.640 |
| L12 Do I get the security deposit back when I leave? | covered | 0.756 | covered | q12 0.756; q06 0.696; q07 0.528 |
| L13 How much is the one-time admission fee? | covered | 0.696 | borderline | q13 0.696; h07 0.642; s12 0.631 |
| L14 price of getting an official transcript copy | covered | 0.557 | uncovered | h07 0.557; q13 0.556; q11 0.549 |
| L15 What is the charge for moving from one campus to another? | covered | 0.850 | covered | h07 0.850; s12 0.720; s14 0.655 |
| L16 How much is a shared room in the hostel for a semester? | covered | 0.725 | covered | s14 0.725; q07 0.656; s12 0.656 |
| L17 What is the rent of a one-person hostel room? | covered | 0.563 | uncovered | q12 0.563; s14 0.533; q07 0.528 |
| L18 when must hostel students be inside on weekends? | covered | 0.658 | borderline | q07 0.658; q05 0.612; s13 0.602 |
| L19 Will I be refunded if I move out of the hostel before the semester ends? | covered | 0.696 | borderline | q06 0.696; q07 0.653; q05 0.650 |
| L20 How many library books can a BS student take home at once? | covered | 0.624 | borderline | q11 0.624; q04 0.619; q07 0.605 |
| L21 How much is charged for each day a library book is late? | covered | 0.589 | uncovered | s13 0.589; s12 0.578; q11 0.560 |
| L22 At what unpaid fine amount does the library stop lending to me? | covered | 0.643 | borderline | s13 0.643; q06 0.580; q03 0.574 |
| L23 How many days do I have to challenge my exam marks? | covered | 0.620 | borderline | q04 0.620; q07 0.604; s13 0.602 |
| L24 If rechecking raises my marks do I get the appeal fee back? | covered | 0.674 | borderline | q06 0.674; s11 0.612; q15 0.606 |
| L25 How long can a start-up use the university's research IP without paying? | covered | 0.676 | borderline | s13 0.676; s14 0.605; q07 0.591 |
| L26 Where do I send my start-up proposal as a faculty member? | covered | 0.625 | borderline | s13 0.625; q09 0.599; q08 0.599 |
| L27 I lost my university ID card, what do I pay for a new one? | covered | 0.627 | borderline | s13 0.627; s14 0.613; q06 0.612 |
| L28 What does the letter W mean on my result? | covered | 0.791 | covered | h06 0.791; q19 0.506; s11 0.502 |
| L29 How long does it take to get a bonafide certificate and what does it cost? | uncovered | 0.600 | uncovered | q04 0.600; s13 0.561; q11 0.561 |
| L30 When is the counselling centre open, and do I need an appointment? | uncovered | 0.600 | borderline | s13 0.600; q05 0.557; q19 0.554 |
| L31 Who is eligible to be allotted a hostel room? | uncovered | 0.564 | uncovered | s13 0.564; q07 0.562; q08 0.559 |
| L32 How do I get a library card and who can become a member? | uncovered | 0.587 | uncovered | s13 0.587; q19 0.582; q09 0.575 |
| L33 Who is allowed to submit an examination appeal, and who decides it? | uncovered | 0.613 | borderline | q19 0.613; q03 0.587; q09 0.581 |
| L34 What reports must a faculty start-up submit, and how often? | uncovered | 0.639 | borderline | s13 0.639; q05 0.600; q09 0.591 |
| L35 Can a student get financial assistance or a fee loan from the university? | uncovered | 0.704 | covered | s13 0.704; q13 0.680; q06 0.654 |
| L36 What are the rules on using mobile phones in the examination hall? | uncovered | 0.640 | borderline | q19 0.640; q09 0.592; q02 0.585 |
| L37 What time does the last campus shuttle leave for the city bus terminal? | uncovered | 0.580 | uncovered | s13 0.580; s12 0.571; h07 0.553 |
| L38 What are the cafeteria opening hours? | uncovered | 0.525 | uncovered | q19 0.525; s13 0.522; q11 0.521 |
| L39 What documents does an international student need to get a visa? | uncovered | 0.647 | borderline | q09 0.647; q19 0.624; s13 0.620 |
| L40 Can I keep a pet in my hostel room? | uncovered | 0.534 | uncovered | q07 0.534; q19 0.519; q12 0.500 |

## Not covered, by declared topic

- **absence condonation**: L02
- **admission fee**: L13
- **appeal fee refund**: L24
- **appeal time limit**: L23
- **bonafide certificate**: L29
- **borrowing limit**: L20
- **borrowing suspension**: L22
- **cafeteria**: L38
- **campus shuttle**: L37
- **counselling centre**: L30
- **examination hall conduct**: L36
- **hostel curfew**: L18
- **hostel eligibility and allotment**: L31
- **hostel pets**: L40
- **hostel room fee**: L17
- **international student visa**: L39
- **leaving the hostel**: L19
- **library fine**: L21
- **library membership**: L32
- **replacement card**: L27
- **start-up IP licence**: L25
- **start-up application**: L26
- **start-up reporting duties**: L34
- **transcript fee**: L14
- **who may appeal and who decides**: L33
