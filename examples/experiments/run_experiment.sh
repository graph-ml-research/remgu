#!/usr/bin/env bash
set -e

# 1. Create a research experiment.
research new \
    --hypothesis "Increasing the learning rate improves model convergence" \
    --motivation-type new

research status

# 2. Let the student perform the experiment.
echo
echo "Experiment created."
echo "Now run your training or experiment code."
read -r -p "Have you completed the experiment? [y/N] " answer

if [[ "$answer" != "y" && "$answer" != "Y" ]]; then
    echo "Experiment is still active."
    echo "Continue your work and run this script again only after completing it."
    exit 0
fi

# 3. Review the result.
echo
read -r -p "What conclusion did you reach? " conclusion
read -r -p "What should be done next? " next_step

# 4. Finish the research run.
research finish \
    --conclusion "$conclusion" \
    --next-step "$next_step"

echo
echo "Experiment completed and reviewed."
research status
