import { describe, it, expect } from 'vitest'
import { dodaj, usun, widoczne, ukryte } from './nowyLead'

const l = (id) => ({ lead: id })

describe('nowyLead', () => {
  it('najnowsze na gorze, bez duplikatu leada', () => {
    let s = dodaj(dodaj([], l('A')), l('B'))
    expect(s.map((o) => o.lead)).toEqual(['B', 'A'])
    s = dodaj(s, l('A'))
    expect(s.map((o) => o.lead)).toEqual(['A', 'B'])
  })
  it('widoczne 3, reszta liczona', () => {
    const s = ['A', 'B', 'C', 'D', 'E'].reduce((acc, id) => dodaj(acc, l(id)), [])
    expect(widoczne(s).map((o) => o.lead)).toEqual(['E', 'D', 'C'])
    expect(ukryte(s)).toBe(2)
    expect(ukryte(usun(s, 'E'))).toBe(1)
    expect(ukryte([l('A')])).toBe(0)
  })
})
