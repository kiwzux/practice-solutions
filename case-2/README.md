# Кейс 2. Восстановление процесса закупки

По журналу из 1 000 заявок восстановлены 8 вариантов процесса и 12 переходов.

- Отчёт в [Markdown](report.md) и [PDF](report.pdf).
- [Код анализа](discover.py), [схема](schema.png), [граф DFG](dfg.png) и [сеть Петри](alpha_net.png).
- [Варианты процесса](variants.csv), [переходы](student_transitions.csv) и [вывод скрипта](run_log.txt).
- [Условие](task.md) и [описание журнала](dataset_description.md).

## Запуск

Скачайте [журнал событий](https://github.com/kiwzux/practice-task-2/blob/main/students%20%282%29.csv) и сохраните его в этой папке как `students (2).csv`. Для построения схем нужна команда `dot` из Graphviz. Из папки `case-2` выполните команды.

```bash
python3 -m pip install -r requirements.txt
python3 discover.py
```
