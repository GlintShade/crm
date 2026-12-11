// Skala interfejsu (ops#459, blok --skala-ui w index.css): #app jest pomniejszony
// transform: scale(). getBoundingClientRect i clientX/clientY sa w pikselach ekranu,
// a style wewnatrz #app w pikselach CSS, wiec odleglosc z ekranu dzielimy przez skale.
// Bez skali (telefon, cofniety blok CSS) zwraca 1.
export function skalaUI() {
  const app = document.getElementById('app')
  if (!app || !app.offsetWidth) return 1
  return app.getBoundingClientRect().width / app.offsetWidth || 1
}
