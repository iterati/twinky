import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import { createServer } from 'node:net'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createInterface } from 'node:readline'
import puppeteer, { type Browser, type Page } from 'puppeteer-core'
import { build } from 'vite'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { chromium } from './chromium'

// The DJ page as twinky serves it, by server.py with a fresh build, in headless Chromium, its tab
// shared by a stubbed getDisplayMedia: a canvas's video, with an 80 Hz tone's audio unless the page
// says none. What is checked as sent is what twinky heard.

const REPO = join(import.meta.dirname, '../..')
const PYTHON = process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python'
// twinky's server on a tree with no network, printing the low band of each music message it hears
const SERVER = `
import sys
sys.path.append('tests')
from patterns import BasicBitch, CircusTent
from server import Server
from support import blender

b = blender([BasicBitch(), CircusTent()])
hear = b.beat.hear
def heard(music):
    print(music['low'], flush=True)
    hear(music)
b.beat.hear = heard
server = Server(b, int(sys.argv[1]), sys.argv[2])
server.start()
print('ready', flush=True)
sys.stdin.read()
server.stop()
`

declare global {
  interface Window {
    asked: DisplayMediaStreamOptions
    shared: MediaStream
    tabAudio: boolean
  }
}

/** The stubbed share, on every load. */
function stubShare() {
  window.tabAudio = true
  navigator.mediaDevices.getDisplayMedia = async (options) => {
    window.asked = options!
    const canvas = document.createElement('canvas')
    const tracks: MediaStreamTrack[] = canvas.captureStream().getVideoTracks()
    if (window.tabAudio) {
      const context = new AudioContext()
      const tone = context.createOscillator()
      const out = context.createMediaStreamDestination()
      tone.frequency.value = 80
      tone.connect(out)
      tone.start()
      tracks.push(...out.stream.getAudioTracks())
    }
    window.shared = new MediaStream(tracks)
    return window.shared
  }
}

async function freePort(): Promise<number> {
  return new Promise((resolve) => {
    const server = createServer().listen(0, () => {
      const { port } = server.address() as { port: number }
      server.close(() => resolve(port))
    })
  })
}

const error = (page: Page) => page.$eval('.listen', (s) => s.querySelector('.error')?.textContent ?? null)
const low = (page: Page) =>
  page.$eval('.listen .meter > div > div', (bar) => parseFloat((bar as HTMLElement).style.width))
const pause = () => new Promise((resolve) => setTimeout(resolve, 500))

describe('listening to a tab on the DJ page', () => {
  let dist: string
  let twinky: ChildProcessWithoutNullStreams
  let url: string
  let browser: Browser
  let page: Page
  // the low band of every music message twinky has heard
  let heard: number[] = []

  beforeAll(async () => {
    dist = mkdtempSync(join(tmpdir(), 'twinky-dj-'))
    await build({ logLevel: 'silent', build: { outDir: dist, emptyOutDir: true } })
    const port = await freePort()
    url = `http://localhost:${port}/`
    twinky = spawn(`${REPO}/.venv/${PYTHON}`, ['-c', SERVER, `${port}`, dist], { cwd: REPO })
    await new Promise<void>((resolve, reject) => {
      let errors = ''
      twinky.stderr.on('data', (data) => (errors += data))
      twinky.on('exit', () => reject(new Error(errors)))
      createInterface(twinky.stdout).on('line', (line) => (line === 'ready' ? resolve() : heard.push(Number(line))))
    })
    browser = await puppeteer.launch({
      executablePath: chromium(),
      args: ['--no-sandbox', '--autoplay-policy=no-user-gesture-required'],
    })
  }, 120_000)

  afterAll(async () => {
    await browser?.close()
    twinky?.stdin.end()
    if (twinky && twinky.exitCode === null) await new Promise((resolve) => twinky.on('exit', resolve))
    rmSync(dist, { recursive: true, force: true })
  }, 120_000)

  /** A fresh DJ page, with the tab's audio shared or not, after Listen to a tab. */
  async function share(audio: boolean) {
    heard = []
    page = await browser.newPage()
    await page.evaluateOnNewDocument(stubShare)
    await page.goto(url)
    await page.evaluate((audio: boolean) => (window.tabAudio = audio), audio)
    const tab = await page.waitForSelector('xpath/.//button[text()="Listen to a tab"]', { timeout: 30_000 })
    await tab!.click()
    await page.waitForSelector('select[aria-label="Input"]')
  }

  const hearsTheTone = () => expect.poll(() => heard.some((low) => low > 0.5), { timeout: 20_000 }).toBe(true)

  it('feeds the analyser the tab audio alone, the video stopped', { timeout: 60_000 }, async () => {
    await share(true)
    await hearsTheTone()
    expect(await page.evaluate(() => window.asked)).toEqual({ audio: true, video: true })
    expect(await page.evaluate(() => window.shared.getVideoTracks().map((track) => track.readyState))).toEqual([
      'ended',
    ])
    expect(await page.evaluate(() => window.shared.getAudioTracks().map((track) => track.readyState))).toEqual(['live'])
    expect(await page.$eval('select[aria-label="Input"]', (s) => (s as HTMLSelectElement).value)).toBe('tab')
    expect(await low(page)).toBeGreaterThan(50)
    expect(await error(page)).toBeNull()
    await page.close()
  })

  it('says so when the share has no audio, and stops', { timeout: 60_000 }, async () => {
    await share(false)
    await page.waitForFunction(() => document.querySelector('.listen .error'), { timeout: 20_000 })
    expect(await error(page)).toBe('No tab audio: pick a tab and tick Share tab audio')
    expect(await page.evaluate(() => window.shared.getTracks().map((track) => track.readyState))).toEqual(['ended'])
    await pause()
    expect(heard).toEqual([])
    await page.close()
  })

  it('stops, and says so, when the share ends', { timeout: 60_000 }, async () => {
    await share(true)
    await hearsTheTone()
    // as the browser ends the track when the tab closes or its sharing stops
    await page.evaluate(() => window.shared.getAudioTracks()[0].dispatchEvent(new Event('ended')))
    await page.waitForFunction(() => document.querySelector('.listen .error'), { timeout: 5_000 })
    expect(await error(page)).toBe('The tab stopped sharing its audio')
    expect(await low(page)).toBe(0)
    // what was on its way arrives, then nothing more
    await pause()
    const sent = heard.length
    await pause()
    expect(heard.length).toBe(sent)
    await page.close()
  })
})
