import puppeteer from 'puppeteer-core'

const browser = await puppeteer.launch({
  executablePath: '/usr/bin/google-chrome',
  headless: true,
  args: ['--no-sandbox', '--disable-setuid-sandbox'],
})

const page = await browser.newPage()
await page.goto('http://127.0.0.1:3000/', { waitUntil: 'networkidle2', timeout: 45000 })
await new Promise((r) => setTimeout(r, 8000))

const ui = await page.evaluate(() => ({
  badge: [...document.querySelectorAll('div')].find((d) => d.textContent === 'Mappls' || d.textContent === 'Carto fallback')?.textContent,
  loading: document.body.textContent?.includes('Loading map…') ?? false,
  canvasCount: document.querySelectorAll('canvas').length,
  offline: document.body.textContent?.includes('OFFLINE') ?? false,
  live: document.body.textContent?.includes('LIVE') ?? false,
}))

console.log(JSON.stringify(ui, null, 2))
await browser.close()