import { expect, test } from '@playwright/test';

test.describe.configure({ mode: 'serial' });

let page;
const errors = [];
const shots = '../docs/screenshots';

test.beforeAll(async ({ browser }) => {
  page = await browser.newPage();
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => m.type() === 'error' && !m.text().includes('401') && errors.push(m.text()));
});

test.afterEach(async ({}, info) => {
  if (info.status === info.expectedStatus || !page) return;
  console.log('FAILED AT', page.url(), (await page.locator('body').innerText()).slice(0, 1500), JSON.stringify(errors));
});

const nav = (name) => page.getByRole('navigation').getByRole('link', { name, exact: true }).click();

test('first account and example agents', async () => {
  await page.goto('/');
  await page.getByLabel('Username').fill('demo');
  await page.getByLabel('Password').fill('demo-password-123');
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
  await nav('Agents');
  await expect(page.locator('.grid article')).toHaveCount(8);
  await page.screenshot({ path: `${shots}/agents.png` });
});

test('create an agent with a step and run it', async () => {
  await page.getByRole('button', { name: 'New agent' }).click();
  await page.getByLabel('Name', { exact: true }).fill('Adder');
  await page.getByLabel('Calculator').check();
  await page.getByRole('button', { name: 'Add step' }).click();
  await page.getByLabel('Arguments (JSON)').fill('{"expression": "{{input.text}}"}');
  await page.getByRole('button', { name: 'Save agent' }).click();
  await expect(page.getByRole('heading', { name: 'Configure Adder' })).toBeVisible();
  await page.screenshot({ path: `${shots}/agent-config.png` });
  await nav('Tasks');
  await page.getByLabel('Agent or workflow').selectOption({ label: 'Adder' });
  await page.getByLabel('Task text').fill('19 * 3');
  await page.getByRole('button', { name: 'Run task' }).click();
  await expect(page.getByTestId('result')).toContainText('57');
});

test('build a workflow on the canvas and run it', async () => {
  await nav('Orchestration');
  await page.getByRole('button', { name: 'New workflow' }).click();
  await page.getByRole('button', { name: 'Tool node' }).click();
  await page.getByRole('button', { name: 'Condition node' }).click();
  const from = page.locator('.react-flow__node[data-id="tool_1"] .react-flow__handle.source');
  const to = page.locator('.react-flow__node[data-id="condition_1"] .react-flow__handle.target');
  await from.dragTo(to);
  await expect(page.locator('.react-flow__edge')).toHaveCount(1);
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText('Workflow saved.')).toBeVisible();
  await page.getByLabel('Test input').fill('hello agents');
  await page.getByRole('button', { name: 'Run', exact: true }).click();
  await expect(page.getByTestId('run')).toContainText('completed');
  await expect(page.getByTestId('run')).toContainText('tool_1 → condition_1');
  await page.screenshot({ path: `${shots}/builder.png` });
  await page.reload();
  await expect(page.locator('.react-flow__node')).toHaveCount(2);
  await expect(page.locator('.react-flow__edge')).toHaveCount(1);
});

test('a destructive action waits for a person', async () => {
  await nav('Files');
  await page.getByLabel('Or create one — file name').fill('old.txt');
  await page.getByLabel('Content').fill('temporary');
  await page.getByRole('button', { name: 'Save file' }).click();
  await expect(page.getByRole('cell', { name: 'old.txt' })).toBeVisible();
  await nav('Agents');
  await page.getByRole('button', { name: 'New agent' }).click();
  await page.getByLabel('Name', { exact: true }).fill('Cleaner');
  await page.getByLabel('File delete', { exact: true }).check();
  await page.getByRole('button', { name: 'Add step' }).click();
  await page.getByLabel('Arguments (JSON)').fill('{"name": "old.txt"}');
  await page.getByRole('button', { name: 'Save agent' }).click();
  await expect(page.getByRole('heading', { name: 'Configure Cleaner' })).toBeVisible();
  await nav('Tasks');
  await page.getByLabel('Agent or workflow').selectOption({ label: 'Cleaner' });
  await page.getByRole('button', { name: 'Run task' }).click();
  await expect(page.getByTestId('approval')).toContainText('Delete the file old.txt');
  await nav('Approvals');
  await page.screenshot({ path: `${shots}/approvals.png` });
  await page.getByRole('button', { name: 'Approve' }).click();
  await expect(page.getByTestId('approval')).toContainText('approved by demo');
  await nav('Files');
  await expect(page.getByText('The folder is empty.')).toBeVisible();
});

test('tools, memory, model status, security and dashboard work', async () => {
  await nav('Tools');
  const calculator = page.locator('article', { has: page.getByRole('heading', { name: 'Calculator' }) });
  await calculator.getByText('Try it').click();
  await calculator.getByLabel('Arguments for Calculator').fill('{"expression": "2+2"}');
  await calculator.getByRole('button', { name: 'Run tool' }).click();
  await expect(calculator).toContainText('"value": 4');
  await nav('Memory');
  await page.getByLabel('Title').fill('Office');
  await page.getByLabel('Content').fill('Siliguri, West Bengal');
  await page.getByRole('button', { name: 'Save memory' }).click();
  await expect(page.getByRole('heading', { name: 'Office' })).toBeVisible();
  await nav('Local models');
  await page.getByRole('button', { name: 'Check Ollama' }).click();
  await expect(page.getByRole('status')).toContainText('not reachable');
  await nav('Security');
  await expect(page.getByRole('cell', { name: 'approval.approve' })).toBeVisible();
  await nav('Dashboard');
  await expect(page.locator('.stat', { hasText: 'Completed' }).locator('strong')).toHaveText('3');
  await page.screenshot({ path: `${shots}/dashboard.png` });
});

test('mobile width has no sideways scroll and there were no console errors', async () => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const route of ['', 'agents', 'agents/new', 'tasks', 'tools', 'memory', 'security', 'builder/1']) {
    await page.goto(`/#/${route}`);
    await page.waitForTimeout(300);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, route).toBeLessThanOrEqual(0);
  }
  await page.goto('/#/');
  await page.screenshot({ path: `${shots}/mobile.png` });
  expect(errors).toEqual([]);
});
