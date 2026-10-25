import type { settings as en } from '../en/settings'

export const settings: typeof en = {
  'settings.profile': 'Profilo',
  'settings.name': 'Nome',
  'settings.color': 'Colore',
  'settings.language': 'Lingua',
  'settings.map': 'Mappa',
  'settings.wheel': 'Rotellina del mouse',
  'settings.wheelZoom': 'Zoom',
  'settings.wheelPan': 'Sposta la mappa',
  'settings.wheelPanHint': 'Ctrl + rotellina per lo zoom. Maiusc + rotellina sposta in orizzontale.',
  'settings.chat': 'Chat',
  'settings.timestamps': "Mostra l'orario dei messaggi",
  'settings.combat': 'Combattimento',
  'settings.turnAutoselect': 'Seleziona il mio token quando inizia il mio turno',
  'settings.turnChime': 'Suona un leggero rintocco quando inizia il mio turno',
  'settings.game': 'Partita',
  'settings.units': 'Unità di misura',
  'settings.metric': 'Metrico',
  'settings.imperial': 'Imperiale',
  'settings.cellMetric': '1 casella = 1,5 m',
  'settings.cellImperial': '1 casella = 5 ft',
  'settings.unitsHint': (p) =>
    `${p.cell}. Cambiando sistema le scale delle pagine vengono convertite (5 ft = 1,5 m, 1 mi = 1,5 km) per tutti i giocatori.`,
  'settings.shortcuts': 'Scorciatoie (?)',
  'settings.credits': 'Crediti e licenze',
  'settings.leaveConfirm': (p) =>
    `Uscire dalla partita? Potrai rientrare${p.name ? ` come ${p.name}` : ''} dalla schermata di ingresso.`,
  'settings.leaveOk': 'Esci',
  'settings.leave': 'Esci dalla partita',
}
