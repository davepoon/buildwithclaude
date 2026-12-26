const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');

const root = path.join(__dirname, '..');
const marketplace = JSON.parse(
  fs.readFileSync(path.join(root, '.claude-plugin', 'marketplace.json'), 'utf8')
);

// Claude Code installs the version from plugin.json and ignores the entry's,
// so a stale entry only misreports the version on the site.
test('local marketplace entries match their plugin.json version', () => {
  const mismatches = [];
  for (const entry of marketplace.plugins) {
    if (typeof entry.source !== 'string' || !entry.version) continue;
    const manifestPath = path.join(root, entry.source, '.claude-plugin', 'plugin.json');
    if (!fs.existsSync(manifestPath)) continue;
    const { version } = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
    if (version && version !== entry.version) {
      mismatches.push(`${entry.name}: marketplace.json ${entry.version}, plugin.json ${version}`);
    }
  }
  assert.deepEqual(mismatches, []);
});
