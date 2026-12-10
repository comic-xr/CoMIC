"""Audit saved results without external packages or extracting the archive."""
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent

def main():
    with ZipFile(ROOT / 'SOURCE_AND_RESULTS.zip') as archive:
        def read(name):
            return json.loads(archive.read('analysis/ml/' + name))
        held = read('held_out_all_results.json')
        refined = read('refined_full_call_results.json')
        for window, methods in held.items():
            for name, result in methods.items():
                predictions = result['predictions']
                assert len(predictions) == 100
                assert len({p['original'] for p in predictions}) == 100
                correct = sum(p['actual'] == p['predicted'] for p in predictions)
                assert correct == result['correct'], (window, name)
        expected = {'always_ai': 50, 'udp_share': 70, 'heuristic': 40,
                    'logistic_regression': 51, 'random_forest': 50,
                    'lstm': 55, 'cnn_lstm': 60}
        for name, count in expected.items():
            assert held['full'][name]['correct'] == count
            print(f'Full-call held-out {name}: {count}/100')
        def ai_ids(result):
            return {p['original'] for p in result['predictions']
                    if p['actual'] == 'AI' and p['predicted'] == 'AI'}
        detected = ai_ids(held['full']['udp_share'])
        assert len(detected) == 20
        for name, result in refined.items():
            assert len(result['predictions']) == 100
            assert sum(p['actual'] == p['predicted'] for p in result['predictions']) == 60
            assert ai_ids(result) == detected
            print(f'Full-call held-out {name}, refined: 60/100')
        for name in ('lstm', 'cnn_lstm'):
            assert ai_ids(held['full'][name]) == detected
        apps = {p['app'] for p in held['full']['udp_share']['predictions']
                if p['original'] in detected}
        assert apps == {'Claude_paid', 'Grok_free'}, apps
        print('Verified shared AI detections: Claude_paid + Grok_free, 20 calls.')
        print('Passed: saved predictions checked; models were not retrained.')

if __name__ == '__main__':
    main()
