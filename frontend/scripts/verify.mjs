import { chromium } from 'playwright'
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'

const origin = 'http://127.0.0.1:5173'
const dir = new URL('../../docs/screenshots/', import.meta.url)
await mkdir(dir, { recursive: true })
const password = process.env.DEMO_PASSWORD
if (!password) throw new Error('Set DEMO_PASSWORD for the synthetic alice account')
const browser = await chromium.launch({ channel: 'chrome', headless: true })
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  page.setDefaultTimeout(120000)
  const button = name => page.getByRole('button', { name, exact: true })
  const shot = async name => {
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false)
    await page.screenshot({ path: fileURLToPath(new URL(name + '.png', dir)), animations: 'disabled' })
  }
  await page.goto(origin)
  await page.getByLabel('Password').waitFor()
  await shot('login')
  await page.getByLabel('Password').fill(password)
  await button('Sign in').click()
  await button('Claim + policy').click()
  assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0)
  await button('Send question').click()
  await page.locator('.sources summary').waitFor({timeout: 30000})
  await page.locator('.sources summary').click()
  await page.getByText('Agent steps').click()
  assert.ok(await page.locator('article').count() >= 2)
  await shot('conversation')
  await page.setViewportSize({ width: 390, height: 844 })
  await page.locator('.history').evaluate(e => e.scrollTop = 0)
  await shot('mobile')
  await button('Access boundary').click()
  await button('Send question').click()
  await page.getByText('Insufficient evidence').waitFor({timeout: 15000})
  assert.equal(await page.locator('.turn').last().locator('article').count(), 0)
  await button('Sign out').click()
  await page.getByLabel('Password').waitFor()
  assert.equal(await page.locator('.turn').count(), 0)
  await page.getByLabel('Demo account').selectOption('casey')
  await page.getByLabel('Password').fill(password)
  await button('Sign in').click()
  await page.getByRole('alert').waitFor()
  assert.equal(await page.locator('.chat').count(), 0)
  if (process.env.DEMO_SERVICE_PASSWORD) {
    await page.getByLabel('Password').fill(process.env.DEMO_SERVICE_PASSWORD)
    await button('Sign in').click()
    await button('Claim status').click()
    await button('Send question').click()
    await page.getByText('Insufficient evidence').waitFor({ timeout: 15000 })
    assert.equal(await page.locator('article').count(), 0)
    await page.reload()
    await page.getByLabel('Password').waitFor()
    console.log('Role change and reload verified.')
  }
  console.log('Desktop, mobile, live citations, restricted query, logout and invalid login verified.')
} finally { await browser.close() }
