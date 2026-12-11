import unittest

from scripts.clean_text import airflow_version, clean_bug, clean_fix, clean_report, normalize, normalize_path

FORM = """### Apache Airflow version

Other Airflow 2 version (please specify below)

### If "Other Airflow 2 version" selected, which one?

2.9.1

### What happened?

The scheduler stops.

### Operating System

Debian 12

### Anything else?

_No response_

### Are you willing to submit PR?

- [x] Yes I am willing to submit a PR!
"""

OLD_FORM = """<!-- Welcome to Apache Airflow! -->

**Apache Airflow version**:

1.10.12

**Kubernetes version (if you are using kubernetes)** (use `kubectl version`): 1.19

**Environment**:

- **OS**: Centos 7

The database is never created.

**What happened**: It fails.
"""


class ReportTests(unittest.TestCase):
    def test_keeps_only_what_describes_the_bug(self):
        self.assertEqual(clean_report(FORM), 'The scheduler stops.')

    def test_reads_the_old_form(self):
        self.assertEqual(clean_report(OLD_FORM), 'The database is never created.\n\nIt fails.')

    def test_keeps_an_error_pasted_into_the_wrong_section(self):
        self.assertIn("KeyError: 'x'", clean_report("### Operating System\n\nKeyError: 'x'"))

    def test_handles_an_empty_report(self):
        self.assertEqual(clean_report(None), '')


class VersionTests(unittest.TestCase):
    def test_finds_the_stated_version(self):
        self.assertEqual(airflow_version(FORM), '2.9.1')
        self.assertEqual(airflow_version(OLD_FORM), '1.10.12')
        self.assertEqual(airflow_version('### Apache Airflow version\n\nmain (development)'), 'main')

    def test_falls_back_to_the_installed_package(self):
        self.assertEqual(airflow_version('apache-airflow==2.2.5\napache-airflow-providers-amazon==3.2.0'), '2.2.5')

    def test_does_not_guess(self):
        self.assertIsNone(airflow_version('It broke after I installed Kubernetes 1.19'))
        self.assertIsNone(airflow_version(None))


class NormalizeTests(unittest.TestCase):
    def test_replaces_details_that_differ_in_every_report(self):
        self.assertEqual(normalize('[2024-05-20T12:03:24.184+0000] failed'), '[<time>] failed')
        self.assertEqual(normalize('run 3f2504e0-4f89-11d3-9a0c-0305e82c3301'), 'run <id>')
        self.assertEqual(normalize('<DAG object at 0x7f2a>'), '<DAG object at <address>>')

    def test_keeps_versions_and_ordinary_numbers(self):
        self.assertEqual(normalize('Airflow 2.10.12 runs 16 tasks'), 'Airflow 2.10.12 runs 16 tasks')

    def test_shortens_machine_paths(self):
        self.assertEqual(
            normalize('File "/usr/lib/python3.8/site-packages/airflow/models/dag.py", line 94, in run'),
            'File "airflow/models/dag.py", in run')
        self.assertEqual(normalize('/opt/airflow/dags/my_dag.py'), 'my_dag.py')
        self.assertEqual(normalize('GET /api/v2/dags'), 'GET /api/v2/dags')

    def test_keeps_the_file_named_by_a_code_link(self):
        self.assertEqual(
            normalize('https://github.com/apache/airflow/blob/abc123/airflow/models/dag.py#L3-L9'),
            'airflow/models/dag.py')


class FixTests(unittest.TestCase):
    def test_removes_every_mention_of_the_issue(self):
        text = 'Handle None.\ncloses: #123\nSee https://github.com/apache/airflow/issues/123 and 123.'
        self.assertNotIn('123', clean_fix(text, 123))
        self.assertIn('Handle None.', clean_fix(text, 123))

    def test_removes_the_form_below_the_description(self):
        self.assertEqual(clean_fix('Handle None.\n---\n**^ Add meaningful description above**\nRead me', 1), 'Handle None.')


class PathTests(unittest.TestCase):
    def test_gives_moved_files_the_same_path(self):
        dag = 'airflow/models/dag.py'
        self.assertEqual(normalize_path('airflow-core/src/' + dag), dag)
        self.assertEqual(normalize_path(dag), dag)
        hook = 'airflow/providers/amazon/aws/hooks/glue.py'
        for folder in ('providers/src/', 'providers/amazon/src/'):
            self.assertEqual(normalize_path(folder + hook), hook)

    def test_leaves_other_paths_alone(self):
        for path in ('airflow/ui/src/airflow.ts', 'chart/values.yaml', 'tests/models/test_dag.py'):
            self.assertEqual(normalize_path(path), path)


class BugTests(unittest.TestCase):
    def test_uses_the_full_file_list_and_keeps_the_original(self):
        bug = {'number': 1, 'title': 'Broken', 'body': FORM, 'fixes': [
            {'number': 2, 'title': 'Fix it', 'body': '', 'files': ['a.py']},
            {'number': 3, 'title': 'Fix it', 'body': None, 'files': ['c.py']},
        ]}
        cleaned = clean_bug(bug, {'2': ['a.py', 'b.py']})
        self.assertEqual([fix['files'] for fix in cleaned['fixes']], [['a.py', 'b.py'], ['c.py']])
        self.assertEqual(cleaned['body'], FORM)


if __name__ == '__main__':
    unittest.main()
