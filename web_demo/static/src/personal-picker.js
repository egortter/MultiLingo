// The generated lesson already carries its own per-exercise progress.
function createPersonalPicker({ tasks, lesson, timer, select, canResume }) {
  const items = tasks.map((task, index) => ({ id: task.exercise_id, number: index + 1, task }));
  const current = items.find(item => item.task === lesson);
  const picker = createPracticePicker({
    items,
    compact: true,
    libraryTitle: "Personal lesson",
    hasHistory: true,
    describe({ task, number }) {
      const group = task.section_label || task.section;
      return {
        title: task.title,
        info: "Task " + number + " · " + group,
        group,
        done: !!task.solved,
        status: task.solved ? "Completed" : "To do"
      };
    },
    // Leave the last unfinished task open instead of shuffling to a repeat.
    allowRandom: () => lesson.solved || tasks.some(task => task !== lesson && !task.solved),
    select({ task }) { select(task); },
    onBrowse() { timer.pause(); },
    onClose() { if (canResume()) timer.start(); }
  });
  picker.update(current);
  document.getElementById("practice-picker").hidden = false;
  return picker;
}
