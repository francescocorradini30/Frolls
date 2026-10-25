import type { app as en } from '../en/app'

export const app: typeof en = {
  'app.signIn': 'Accedi per giocare.',
  'app.notInGame': "Non fai parte di questa partita. Chiedi al GM il link d'invito.",
  'app.gone': 'Questa partita non esiste più.',
  'app.toLobby': 'Vai alla lobby',
  'top.connecting': 'Connessione…',
  'top.online': 'Online',
  'top.offline': 'Offline',
  'top.pageName': 'Nome della pagina',
  'top.deletePage': (p) => `Eliminare la pagina "${p.name}" con tutto il suo contenuto?`,
  'top.pages': 'Pagine',
  'top.playersPage': 'Pagina dei giocatori',
  'top.pageActions': 'Azioni della pagina',
  'top.moveAll': 'Sposta qui tutti i giocatori',
  'top.moveOne': (p) => `Sposta qui solo ${p.name}`,
  'top.pageSettings': 'Impostazioni della pagina',
  'top.newPage': 'Nuova pagina',
  'top.update': 'Aggiorna · ricarica',
  'top.updateTitle': (p) => `È uscito Frolls ${p.server} (questa pagina usa la ${p.client})`,
  'top.playersOnline': 'Giocatori online',
  'top.turnOrder': 'Ordine dei turni',
}
