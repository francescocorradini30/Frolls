# ruff: noqa: E501 - one text per line reads better than wrapped strings
"""Italian texts of the game options catalog (app/game/options.py), keyed by the English text."""

IT_OPTIONS: dict[str, str] = {
    # Sections
    "Automation": "Automazione",
    "Combat": "Combattimento",
    "House rules": "Regole della casa",
    "Visibility": "Visibilità",
    "Characters": "Personaggi",
    # npc_hp
    "Monsters' hit points, for players": "Punti ferita dei mostri, per i giocatori",
    'Tokens that no player controls. With "How hurt they look" players see the bar in quarters, never the numbers.': 'Token che nessun giocatore controlla. Con "Quanto sembrano feriti" i giocatori vedono la barra a quarti, mai i numeri.',
    "Hidden": "Nascosti",
    "How hurt they look": "Quanto sembrano feriti",
    "Numbers": "Numeri",
    # show_monster_ac
    "Show monsters' AC on attack cards": "Mostra la CA dei mostri sulle carte d'attacco",
    "Off: players see Hit or Miss but not the number they rolled against.": "Spento: i giocatori vedono Colpito o Mancato ma non il numero contro cui hanno tirato.",
    # hide_monster_rolls
    "Hide monster dice": "Nascondi i dadi dei mostri",
    "Players see the result of a monster's attack (hit, miss, damage) but not the dice, as behind a GM screen.": "I giocatori vedono il risultato dell'attacco di un mostro (colpito, mancato, danni) ma non i dadi, come dietro lo schermo del GM.",
    # advancement
    "How characters level up": "Come salgono di livello i personaggi",
    "Free: Level up is always there. Experience points: when the character's XP reach the next level (SRD table). Milestones: when the GM grants a level. The GM can always level up a character.": "Libero: il passaggio di livello è sempre disponibile. Punti esperienza: quando i PE del personaggio raggiungono il livello successivo (tabella SRD). Traguardi: quando il GM concede un livello. Il GM può sempre far salire di livello un personaggio.",
    "Freely": "Liberamente",
    "Experience points": "Punti esperienza",
    "Milestones": "Traguardi",
    # encounter_reveal_starts_combat
    "Revealing an encounter starts combat": "Rivelare un incontro avvia il combattimento",
    "On: Reveal on a prepared encounter shows its monsters and puts them in the tracker with the player characters on the page, rolling initiative.": "Acceso: Rivela su un incontro preparato mostra i suoi mostri e li mette nel tracker con i personaggi dei giocatori presenti sulla pagina, tirando l'iniziativa.",
    # show_auras
    "Draw auras on the map": "Disegna le aure sulla mappa",
    "Auras of creatures (Fire Aura, Aura of Protection) as rings around their tokens, while they work.": "Le aure delle creature (Aura di fuoco, Aura di protezione) come anelli attorno ai loro token, finché funzionano.",
    "For everyone": "Per tutti",
    "For the GM only": "Solo per il GM",
    "Never": "Mai",
    # show_adds_to_journal
    "Showing a handout shares it": "Mostrare una dispensa la condivide",
    "On: a handout shown to players also appears in their journal, to read again later.": "Acceso: una dispensa mostrata ai giocatori compare anche nel loro journal, per rileggerla dopo.",
    # group_check_rule
    "A group check succeeds when": "Una prova di gruppo riesce quando",
    "A check the GM asks of several creatures with a DC gets a group result. The rules: the group succeeds if at least half of them succeed.": "Una prova con CD che il GM chiede a più creature ha un risultato di gruppo. Le regole: il gruppo riesce se almeno metà riesce.",
    "At least half succeed": "Almeno metà riesce",
    "Everyone succeeds": "Tutti riescono",
    "No group result": "Nessun risultato di gruppo",
    # players_roll
    "Players roll their own saving throws": "I giocatori tirano i propri tiri salvezza",
    "On: a player whose character must save gets a Roll prompt, and the result applies when they click (the GM can roll the rest). Off, or when the player is offline: rolled for them like the monsters'. Monsters always roll at once.": "Acceso: un giocatore il cui personaggio deve fare un tiro salvezza riceve un bottone Tira, e il risultato si applica quando clicca (il GM può tirare per gli altri). Spento, o se il giocatore è offline: si tira per lui come per i mostri. I mostri tirano sempre subito.",
    # auto_cover
    "Cover from creatures in the way": "Copertura dalle creature in mezzo",
    "On: a creature between the attacker and the target gives it Half Cover (+2 AC), "
    "unless the attacker chose better cover by hand. Walls and objects stay by hand.": "Attiva: una creatura tra l'attaccante e il bersaglio gli dà mezza copertura (+2 CA), "
    "a meno che l'attaccante non abbia scelto a mano una copertura migliore. Muri e oggetti restano a mano.",
    # flanking
    "Flanking": "Fiancheggiamento",
    "Optional rule: a melee attacker and an ally on opposite sides of an enemy flank it.": "Regola opzionale: un attaccante in mischia e un alleato sui lati opposti di un nemico lo fiancheggiano.",
    "Off": "Spento",
    "Advantage": "Vantaggio",
    "+2 to hit": "+2 per colpire",
    # crit_rule
    "Critical hit damage": "Danni dei colpi critici",
    "Rules as written: roll the damage dice twice. Max + roll: one set of dice at their maximum plus one rolled set.": "Regole: tira due volte i dadi dei danni. Massimo + tiro: una serie di dadi al massimo più una serie tirata.",
    "Roll the dice twice (rules)": "Tira i dadi due volte (regole)",
    "Max dice + roll": "Dadi al massimo + tiro",
    # initiative_mode
    "Initiative": "Iniziativa",
    "Individual: every creature rolls. Same monsters together: identical monsters share one roll. Sides: one roll for the players' side and one for the GM's, the higher side acts first.": "Individuale: ogni creatura tira. Mostri uguali insieme: i mostri identici condividono un tiro. Schieramenti: un tiro per i giocatori e uno per il GM, agisce prima lo schieramento più alto.",
    "Individual": "Individuale",
    "Same monsters together": "Mostri uguali insieme",
    "Sides": "Schieramenti",
    # initiative_reroll
    "Reroll initiative every round": "Ritira l'iniziativa ogni round",
    "At the start of each round everyone rolls initiative again.": "All'inizio di ogni round tutti tirano di nuovo l'iniziativa.",
    # track_movement
    "Track movement": "Conta il movimento",
    "Count the distance moved by the creature whose turn it is and show what is left of its speed.": "Conta la distanza percorsa dalla creatura di turno e mostra quanta velocità le resta.",
    # skip_defeated
    "Skip defeated creatures": "Salta le creature sconfitte",
    "Next turn jumps over monsters at 0 hit points and dead creatures.": "Il turno successivo salta i mostri a 0 punti ferita e le creature morte.",
    # opportunity_prompts
    "Offer opportunity attacks": "Proponi gli attacchi di opportunità",
    "During combat, when a creature leaves a hostile creature's reach without Disengaging, that creature's controller gets an Attack button (it never blocks the move).": "In combattimento, quando una creatura esce dalla portata di una creatura ostile senza Disimpegnarsi, chi controlla quella creatura riceve un bottone Attacca (non blocca mai il movimento).",
    # auto_apply
    "Apply attack and spell results": "Applica i risultati di attacchi e incantesimi",
    "Auto: hits, damage, healing and failed saves are applied at once, with an Undo button on the chat card. Confirm: everything is rolled and computed, the GM clicks Apply. Manual: only buttons in chat, anyone applies by hand.": "Automatico: colpi, danni, cure e tiri salvezza falliti si applicano subito, con un bottone Annulla sulla carta in chat. Conferma: tutto viene tirato e calcolato, il GM clicca Applica. Manuale: solo bottoni in chat, chiunque applica a mano.",
    "Automatically, with Undo": "Automaticamente, con Annulla",
    "After the GM confirms": "Dopo la conferma del GM",
    "By hand": "A mano",
    # potion_action
    "Drinking or giving a potion takes": "Bere o dare una pozione richiede",
    "SRD 5.2: a Bonus Action. Many tables still play it as an action (the 2014 rule).": "SRD 5.2: un'azione bonus. Molti tavoli la giocano ancora come azione (la regola del 2014).",
    "A Bonus Action (SRD 5.2)": "Un'azione bonus (SRD 5.2)",
    "An action": "Un'azione",
    # player_claim
    "Players can claim an unassigned character": "I giocatori possono reclamare un personaggio libero",
    "A player without a character sees the player characters nobody plays yet in the Journal and can take one.": "Un giocatore senza personaggio vede nel Journal i personaggi giocanti che nessuno interpreta e può prenderne uno.",
    # player_creation
    "Players create and level up their own characters": "I giocatori creano i propri personaggi e li fanno salire di livello",
    "Off: only the GM builds characters and grants levels.": "Spento: solo il GM crea i personaggi e concede i livelli.",
    # player_homebrew
    "Players write their own species, backgrounds, subclasses and feats": "I giocatori scrivono le proprie specie, background, sottoclassi e talenti",
    "In the creation wizard and the level up; the GM finds them in Homebrew and can edit them.": "Nella creazione guidata e nel level up; il GM li trova in Homebrew e può modificarli.",
    # ability_scores
    "Ability score methods": "Metodi per le caratteristiche",
    "Standard array and point buy are always allowed.": "Serie standard e acquisto a punti sono sempre ammessi.",
    "Standard array or point buy": "Serie standard o acquisto a punti",
    "Also 4d6 (rolled in chat)": "Anche 4d6 (tirati in chat)",
    "Also typed by hand": "Anche scritti a mano",
    # point_buy_max, point_buy_points
    "Point buy: highest score": "Acquisto a punti: punteggio massimo",
    "15 is the rule; above it a score costs more (16 = 11, 17 = 13, 18 = 16 points).": "La regola è 15; oltre, un punteggio costa di più (16 = 11, 17 = 13, 18 = 16 punti).",
    "Point buy: points to spend": "Acquisto a punti: punti da spendere",
    "27 is the rule.": "La regola è 27.",
    # start_level
    "Starting level for new characters": "Livello iniziale dei nuovi personaggi",
    "The level the creation wizard starts from.": "Il livello da cui parte la creazione guidata.",
    # hp_on_level
    "Hit points when levelling up": "Punti ferita al passaggio di livello",
    "Average: half the die + 1. Roll: the server rolls the die in chat.": "Media: metà del dado + 1. Tiro: il server tira il dado in chat.",
    "Average": "Media",
    "Roll": "Tiro",
    "The player chooses": "Sceglie il giocatore",
    # encumbrance
    "Track carrying capacity": "Conta la capacità di carico",
    "Strength × 15 lb (×2 Large, ½ Tiny), 50 coins weigh 1 lb. The inventory shows the load, red when over capacity.": "Forza × 15 lb (×2 Grande, ½ Minuscola), 50 monete pesano 1 lb. L'inventario mostra il carico, in rosso quando supera la capacità.",
    "Players only (not the GM)": "Solo i giocatori (non il GM)",
    "Everyone": "Tutti",
    "No one (only a warning)": "Nessuno (solo un avviso)",
    "Who is stopped from acting twice": "Chi non può agire due volte",
    "In combat, a second action, bonus action or reaction in the same turn (beyond those a feature grants, like Action Surge) is refused; otherwise the card shows a warning.": "In combattimento, una seconda azione, azione bonus o reazione nello stesso turno (oltre a quelle date da un privilegio, come Azione impetuosa) è rifiutata; altrimenti la carta mostra un avviso.",
    "Who is stopped from attacking out of reach": "Chi non può attaccare fuori portata",
    "A melee attack beyond its reach or a ranged attack beyond its long range is refused; otherwise it is rolled with a warning.": "Un attacco in mischia oltre la portata o a distanza oltre la gittata lunga è rifiutato; altrimenti si tira con un avviso.",
    "Who is stopped from moving beyond Speed": "Chi non può muoversi oltre la Velocità",
    "In combat, the creature whose turn it is can't be moved farther than its Speed (doubled by each Dash). Needs Track movement.": "In combattimento, la creatura di turno non può essere spostata oltre la sua Velocità (raddoppiata da ogni Scatto). Serve «Conta il movimento».",
}
