import assert from 'node:assert/strict';
import test from 'node:test';

import {rememberStage3Transfer, stage3PayloadFromMessage} from '../frontend/vida-ui/stage3-bridge.js';

test('stage 3 transfer accepts only the SolarSanj origin and drops secrets', () => {
  const data = {
    type: 'vida-stage3-transfer',
    payload: {
      data_version: '2025-STEP3-V2',
      summary: {totalWh: 80000, peakW: 5000},
      items: [{device: 'pump', watts: 1500, count: 1}],
      token: 'secret-token',
      api_key: 'secret-key',
    },
  };
  const accepted = stage3PayloadFromMessage('https://solarsanj.ir', data);
  assert.equal(accepted.data_version, '2025-STEP3-V2');
  assert.equal(accepted.summary.peakW, 5000);
  assert.equal('token' in accepted, false);
  assert.equal('api_key' in accepted, false);
  assert.equal(stage3PayloadFromMessage('https://evil.example', data), null);
  assert.equal(stage3PayloadFromMessage('https://solarsanj.ir', {type: 'other', payload: data.payload}), null);

  const storage = new Map();
  const memory = {
    setItem(key, value) { storage.set(key, value); },
    getItem(key) { return storage.get(key) || null; },
  };
  assert.equal(rememberStage3Transfer(memory, 'https://solarsanj.ir', data), true);
  const stored = JSON.parse(memory.getItem('vidaStage3Transfer'));
  assert.equal(stored.summary.totalWh, 80000);
  assert.equal(JSON.stringify(stored).includes('secret'), false);
  assert.equal(rememberStage3Transfer(memory, 'https://vida-ai.solarsanj.ir', data), false);
});
