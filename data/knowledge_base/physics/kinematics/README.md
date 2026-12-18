# AMYPO Knowledge Base — Physics: Kinematics

This folder contains topic-focused Markdown documents intended for ingestion by AMYPO's RAG document loader.

## Contents
- `01_distance_and_displacement.md`
- `02_speed_and_velocity.md`
- `03_acceleration.md`
- `04_equations_of_motion.md`
- `05_motion_graphs.md`
- `06_question_generation_guidelines.md`
- `07_practice_questions.md`
- `08_practice_answer_key.md`

## Suggested ingestion
Copy this entire `kinematics` folder into:

`data/knowledge_base/physics/kinematics/`

The loader should discover each `.md` file recursively. Keep the files separate: retrieval can then select the most relevant topic instead of retrieving one very large document.

## Content and accuracy notes
These are newly prepared general educational notes, not extracted from a supplied textbook or a specified curriculum. Check terminology, notation, and expected depth against the syllabus AMYPO is intended to support before treating them as authoritative curriculum material.

The equations of motion in file 04 assume constant acceleration in a straight line. The speed/velocity distinction in file 02 is intentional: speed uses distance, while average velocity uses displacement.
