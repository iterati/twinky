import { existsSync } from 'node:fs'
import { delimiter, join } from 'node:path'

// CHROMIUM, else Chromium or Chrome on the PATH, else the Mac's or Windows' Chrome
export function chromium(): string {
  const found = [
    process.env.CHROMIUM,
    ...(process.env.PATH ?? '')
      .split(delimiter)
      .flatMap((dir) => ['chromium', 'chromium-browser', 'google-chrome'].map((name) => join(dir, name))),
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    join(process.env.PROGRAMFILES ?? '', 'Google/Chrome/Application/chrome.exe'),
  ].find((path) => path && existsSync(path))
  if (!found) throw new Error('No Chromium or Chrome: name one in CHROMIUM')
  return found
}
