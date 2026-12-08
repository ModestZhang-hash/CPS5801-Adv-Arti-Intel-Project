from datetime import datetime, timedelta, timezone
from pathlib import Path
import copy
import sys
import unittest
sys.path.insert(0, str(Path(__file__).parent))
import live_transport


class ActivationRules(unittest.TestCase):
    def test_provider_identity_is_not_inferred_from_requested_model(self):
        response = {'model': 'openai/gpt-4.1-mini', 'provider': 'OpenAI'}
        with self.assertRaises(ValueError): live_transport.validate_identity(response, 'generator')

    def test_exact_provider_metadata_passes_and_fallback_or_model_drift_fails(self):
        raw = {'model': 'openai/gpt-4.1-mini', 'provider': 'OpenAI', 'openrouter_metadata': {
            'requested': 'openai/gpt-4.1-mini', 'routing_strategy': 'direct', 'fallback': False,
            'provider_attempts': [{'provider': 'OpenAI', 'model': 'openai/gpt-4.1-mini-2025-04-14'}]}}
        live_transport.validate_identity(raw, 'generator')
        for key in ('fallback', 'provider', 'model'):
            wrong = copy.deepcopy(raw)
            if key == 'fallback': wrong['openrouter_metadata']['fallback'] = True
            elif key == 'provider': wrong['openrouter_metadata']['provider_attempts'][0]['provider'] = 'Other'
            else: wrong['openrouter_metadata']['provider_attempts'][0]['model'] = 'openai/new-model'
            with self.subTest(key=key), self.assertRaises(ValueError): live_transport.validate_identity(wrong, 'generator')

    def test_usage_cost_and_reservation_are_bounded(self):
        wire = {'model': 'openai/gpt-4.1-mini', 'max_tokens': 200, 'messages': []}
        self.assertGreater(live_transport.cost_bound(wire, 'generator'), 0)
        self.assertEqual(str(live_transport.usage_cost({'prompt_tokens':100,'completion_tokens':20}, 'generator')), '0.000072')
        with self.assertRaises(ValueError): live_transport.usage_cost({'prompt_tokens':-1,'completion_tokens':20}, 'generator')


if __name__ == '__main__': unittest.main(verbosity=2)
