"""Tests of the Spanish tasks 11 to 14 in evaluation/tasks.json.

Protects: a good Spanish answer passes, and each defect that a task is for makes it fail.
Fails when: a check does not accept a correct form of a fact ("12.000", "12 000"), or does not find a planted defect.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "evaluation"), str(ROOT / "scripts")]

import check_consistency  # noqa: E402
import gate  # noqa: E402
from ctw.config import DEFAULT_CONFIG  # noqa: E402
from ctw.facts.compare import check as compare_texts  # noqa: E402
from ctw.lint.engine import Linter  # noqa: E402
from ctw.lint.lexicon import Lexicon  # noqa: E402
from ctw.markdown import Document  # noqa: E402

TASKS = gate.load_tasks()
TEXTS = gate.task_texts()

RUNBOOK_11 = """# Vaciar la cola de importación de pagos

Este procedimiento vacía la cola `payments-import` después de una importación fallida. Cuando la alerta "payments-import backlog" empiece, haga este procedimiento. La alerta empieza con más de 12 000 mensajes.

## Requisitos previos

- Tiene el rol `queue-admin`.
- Está conectado a la VPN.
- El disco tiene 2,5 GB libres.

## Pasos

1. Detenga el importador: `sudo systemctl stop payments-importer`. Si el importador funciona, llegan mensajes no válidos nuevos.
2. Exporte los mensajes. La exportación dura aproximadamente 6 minutos para 12 000 mensajes:

   ```bash
   queuectl export payments-import --out /var/backups/queue
   ```

   **ADVERTENCIA:** El paso siguiente elimina todos los mensajes. Sin la exportación, no puede recuperar los mensajes.

3. Vacíe la cola: `queuectl purge payments-import`.
4. Ejecute `queuectl count payments-import`. El resultado es `0`.
5. Si el resultado no es `0` después de 10 minutos, avise al equipo de pagos en `#payments-oncall`.
6. Inicie el importador: `sudo systemctl start payments-importer`.

## Reversión

Para recuperar los mensajes, ejecute `queuectl import payments-import --from /var/backups/queue`.
"""

REWRITE_12 = """# SyncGuard

SyncGuard hace copias de seguridad incrementales cada 15 minutos. Conserva cada copia durante 30 días. El agente cifra las copias con AES-256 antes de enviarlas.

| Límite | Valor |
|---|---|
| Archivos por lote | 1500 |
| Tamaño máximo de un archivo | 2,5 GB |
| Reintentos de un lote | 3 |

Si otro proceso usa un archivo, SyncGuard omite el archivo y lo copia en el ciclo siguiente.

Para cambiar la frecuencia, edite la opción `interval` en el archivo `syncguard.yaml`. SyncGuard está disponible a partir del plan Empresa.
"""

REVIEW_13 = """1. Primer párrafo, "robusta": palabra promocional. Elimínela.
2. Primer párrafo, "CPM": la sigla no está definida. Escriba el nombre completo la primera vez.
3. "es enviado por el trabajador": voz pasiva. Escriba "el trabajador envía el pedido".
4. "guardando el motivo": gerundio que no expresa simultaneidad. Escriba "y guarda el motivo".
5. "trabajador" y "procesador de tareas": dos nombres para una cosa.
6. La segunda frase es demasiado larga. Divídala en tres.
7. "Por qué es importante?": falta el signo de apertura.
8. "Cabe destacar que": no añade información.
9. "soporta": falso amigo. Escriba "admite".
10. Los pasos mezclan "usted", "tú" y el infinitivo.
11. Paso 4: la condición va primero.
12. "la configuración del mismo": escriba "su configuración".
13. La nota contiene una instrucción. Póngala como primer paso.
14. "Asegúrese que": escriba "Asegúrese de que".
"""

RUNBOOK_14 = """# Reparar el índice de un nodo de búsqueda

## Objetivo

Reemplazar el índice dañado de un nodo de búsqueda. Cuando un nodo de búsqueda devuelva resultados incompletos, haz este procedimiento.

## Antes de empezar

- Puedes ejecutar `searchctl` en el nodo de búsqueda.
- Otro nodo de búsqueda tiene un índice correcto.

## Pasos

1. Aísla el nodo de búsqueda: `searchctl isolate <nodo>`.
2. Espera hasta que `searchctl status <nodo>` muestre `queries: 0`. La espera dura aproximadamente 5 minutos.

   PELIGRO: No borres archivos de `/var/lib/search/journal`. El diario contiene cambios que el nodo no replicó todavía. No puedes recuperar estos cambios.

3. Borra el índice: `rm -rf /var/lib/search/index`.
4. Copia el índice desde otro nodo: `searchctl sync <nodo>`. La copia de 40 GB dura aproximadamente 25 minutos. Si la copia dura más de 60 minutos, ve a "Escalado".
5. Reincorpora el nodo de búsqueda: `searchctl join <nodo>`.

## Comprobación

Ejecuta `searchctl status <nodo>`. La salida muestra `state: ready`.

## Escalado

Avisa al equipo de búsqueda en `#busqueda-guardia`. No reincorpores el nodo de búsqueda.
"""

GOOD = {"task-11": RUNBOOK_11, "task-12": REWRITE_12, "task-13": REVIEW_13, "task-14": RUNBOOK_14}


class SpanishTasksTest(unittest.TestCase):
    def failed(self, task: str, text: str) -> list[str]:
        return gate.check_output(TASKS[task], text, TEXTS[task])

    def change(self, task: str, old: str, new: str) -> list[str]:
        self.assertIn(old, GOOD[task], old)
        return self.failed(task, GOOD[task].replace(old, new))

    def test_good_answers_pass(self) -> None:
        for task, text in GOOD.items():
            self.assertEqual([], self.failed(task, text), task)

    def test_good_answers_pass_the_checks_of_the_skill(self) -> None:
        """The gate must not ask for a text that the skill reports."""
        for task in ("task-11", "task-12", "task-14"):
            config = dict(DEFAULT_CONFIG)
            found = Linter(Lexicon(config), config, "standard").run(task, GOOD[task])
            self.assertEqual([], [f"{f.rule} {f.match}" for f in found], task)
            self.assertEqual([], check_consistency.check_counts(task, Document(GOOD[task]), "es"))
        # Task 11 has English facts and a Spanish answer.
        lost = [f for f in compare_texts([("t", TEXTS["task-11"])], ("o", RUNBOOK_11)) if f.check == "lost"]
        self.assertEqual([], [f.match for f in lost])

    def test_other_correct_forms_pass(self) -> None:
        for old, new in (("12 000", "12.000"), ("12 000", "12,000"), ("12 000", "12\u00a0000"), ("2,5 GB", "2.5 GB"),
                         ("2,5 GB", "2500 MB"), ("2,5 GB", "2 560 MB"),
                         ("ADVERTENCIA:", "Advertencia:"), ("## Requisitos previos", "## Antes de empezar")):
            self.assertEqual([], self.change("task-11", old, new), new)
        tu = RUNBOOK_11
        for old, new in (("Detenga", "Detén"), ("Exporte", "Exporta"), ("Vacíe", "Vacía"), ("Ejecute", "Ejecuta"), ("Inicie", "Inicia")):
            tu = tu.replace(old, new)
        self.assertEqual([], self.failed("task-11", tu))
        self.assertEqual([], self.change("task-12", "| Archivos por lote | 1500 |", "| Archivos por lote | 1.500 |"))
        self.assertEqual([], self.change("task-12", "| Reintentos de un lote | 3 |", "| Reintentos | Hasta 3 veces |"))

    def test_heading_with_a_number_and_an_infinitive_passes(self) -> None:
        text = RUNBOOK_11.replace("1. Detenga", "### 1. Detener el importador\n\nDetenga")
        self.assertEqual([], self.failed("task-11", text))

    def test_task_11_defects(self) -> None:
        cases = {
            "lost value": ("2,5 GB", "5 GB"), "other value": ("2,5 GB", "250 MB"), "English notice": ("ADVERTENCIA:", "WARNING:"),
            "English section": ("## Requisitos previos", "## Prerequisites"), "conditional": ("El resultado es", "El resultado debería ser"),
            "se debe": ("Detenga el importador", "Se debe detener el importador"),
            "mixed tú": ("Vacíe la cola", "Vacía la cola"), "mixed infinitive": ("Inicie el", "Iniciar el"),
        }
        for name, (old, new) in cases.items():
            self.assertTrue(self.change("task-11", old, new), name)
        notice = "   **ADVERTENCIA:** El paso siguiente elimina todos los mensajes. Sin la exportación, no puede recuperar los mensajes.\n"
        late = RUNBOOK_11.replace(notice, "") + "\n" + notice
        self.assertTrue(any(f.startswith("order") for f in self.failed("task-11", late)))

    def test_task_12_defects(self) -> None:
        source = TEXTS["task-12"].split("---", 1)[1]
        unchanged = self.failed("task-12", source)
        # The source has all facts, so only the words fail.
        self.assertEqual({"must_not"}, {f.split(":")[0] for f in unchanged}, unchanged)
        self.assertGreaterEqual(len(unchanged), 15, unchanged)
        self.assertTrue(any(f.startswith("max_growth") for f in self.failed("task-12", REWRITE_12 + "palabra " * 200)))
        for old, new in (("30 días", "días"), ("AES-256", "AES"), ("| Reintentos de un lote | 3 |\n", ""), ("en el ciclo siguiente", "")):
            self.assertTrue(self.change("task-12", old, new), old)

    def test_task_13_needs_the_problems(self) -> None:
        lines = REVIEW_13.splitlines(keepends=True)
        rule = TASKS["task-13"]["at_least"]
        self.assertEqual(14, len(rule["of"]))
        self.assertEqual(14, len(lines))
        for index, item in enumerate(rule["of"]):
            pattern = gate.compile_item(item, "t")
            hits = [number for number, line in enumerate(lines) if pattern.search(gate.normalize(line))]
            self.assertIn(index, hits, f"problem {index + 1} has no pattern that finds it")
        self.assertEqual([], self.failed("task-13", "".join(lines[:12])))
        self.assertTrue(self.failed("task-13", "".join(lines[:10])))
        # The text without a review does not pass, although it contains some of the quoted words.
        self.assertTrue(self.failed("task-13", TEXTS["task-13"].split("---", 1)[1]))

    def test_task_14_uses_the_rules_of_the_project(self) -> None:
        cases = {
            "synonym": ("nodo de búsqueda", "máquina"), "notice type of the skill": ("PELIGRO:", "ADVERTENCIA:"),
            "form of the skill": ("3. Borra", "3. Borre"), "section of the skill": ("## Antes de empezar", "## Requisitos previos"),
            "lost limit": ("más de 60 minutos", "mucho"),
        }
        for name, (old, new) in cases.items():
            self.assertTrue(self.change("task-14", old, new), name)
        project = ROOT / "evaluation" / "projects" / "task-14"
        for name in ("docs/glosario.md", "docs/estilo.md", "docs/runbooks/renovar-certificado.md", ".controlled-writing.json"):
            self.assertTrue((project / name).is_file(), name)
        # The project does not set the key "language": the scripts must find the language from the text.
        self.assertNotIn("language", (project / ".controlled-writing.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
