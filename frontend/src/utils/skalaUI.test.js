import { afterEach, describe, expect, it } from 'vitest'
import { skalaUI } from './skalaUI'

function app(szerokoscEkranu, szerokoscCss) {
  const el = document.createElement('div')
  el.id = 'app'
  Object.defineProperty(el, 'offsetWidth', { value: szerokoscCss })
  el.getBoundingClientRect = () => ({ width: szerokoscEkranu })
  document.body.appendChild(el)
}

afterEach(() => document.getElementById('app')?.remove())

describe('skalaUI', () => {
  it('bez #app zwraca 1', () => expect(skalaUI()).toBe(1))
  it('bez skali zwraca 1', () => {
    app(1440, 1440)
    expect(skalaUI()).toBe(1)
  })
  it('przy scale(0.9) zwraca 0.9', () => {
    app(1440, 1600)
    expect(skalaUI()).toBeCloseTo(0.9)
  })
  it('niewidoczny #app (offsetWidth 0) zwraca 1', () => {
    app(0, 0)
    expect(skalaUI()).toBe(1)
  })
})
