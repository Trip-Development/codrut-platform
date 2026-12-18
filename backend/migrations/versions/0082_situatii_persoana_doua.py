"""practice_daily_situations: „O replică pe zi” la persoana a doua, cu rolul numit (plicul 286)

Hotărârea [situatii-persoana-2] (chatul aplicației, după Carta lui Cody, STARE 10 dec 20:20).
Textele: SPEC-CODY/FISE/situatii-replica-zilei-persoana-2-de-aprobat.md (4dece38e…3bb7e9).
Datele sunt INGHETATE aici (ca la 0073), niciun import din `codrut`, niciun fisier citit:
SITUATII_NOI din `obiective/situatii-comunicare-asertiva-persoana-2.json` (9bf355d6…ca0f),
SITUATII_VECHI din `obiective/situatii-comunicare-asertiva.json` (aaca6c5d…fb325), scrise de
.audit/cody-plic286/j0_constante_286.py. Schimbarea e IN LOC, dupa (obiectiv, ordine): id-urile
raman, replicile vechi raman legate. Fiecare UPDATE cere si textul vechi (paza). `downgrade` pune
textele vechi la loc si scoate coloana.

Revision ID: 0082_situatii_persoana_doua
Revises: 0081_knowledge_test_answers
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0082_situatii_persoana_doua"
down_revision = "0081_knowledge_test_answers"
branch_labels = None
depends_on = None

CATALOG = 'comunicare-asertiva'
SITUATII_VECHI = ({'obiectiv_nr': 1,
  'ordine': 1,
  'text': 'vineri, 17:00, șeful îți mai dă un raport „urgent”.'},
 {'obiectiv_nr': 1,
  'ordine': 2,
  'text': 'Luni dimineață, șeful îți cere să preiei și ședința săptămânală a altui '
          'departament, „doar o lună”.'},
 {'obiectiv_nr': 1,
  'ordine': 3,
  'text': 'Ai deja trei termene vineri. Șeful îți scrie pe chat: „Mai bagi și '
          'prezentarea pentru board, da?”'},
 {'obiectiv_nr': 2,
  'ordine': 1,
  'text': '„Raportul tău e neglijent, mă întreb dacă ești potrivit.”'},
 {'obiectiv_nr': 2,
  'ordine': 2,
  'text': 'După ședință, șeful îți spune: „Nu te-am simțit implicat în proiect în '
          'ultima vreme.”'},
 {'obiectiv_nr': 2,
  'ordine': 3,
  'text': 'În evaluare scrie: „Comunicarea trebuie îmbunătățită.” Nimic altceva.'},
 {'obiectiv_nr': 3,
  'ordine': 1,
  'text': 'șeful vrea rezultate în două săptămâni, fără oameni în plus.'},
 {'obiectiv_nr': 3,
  'ordine': 2,
  'text': 'Proiectul s-a dublat, dar bugetul a rămas același. Ai cinci minute cu '
          'șeful înainte de comitet.'},
 {'obiectiv_nr': 3,
  'ordine': 3,
  'text': 'Colegul care te ajuta pleacă în concediu trei săptămâni, chiar în '
          'perioada de lansare.'},
 {'obiectiv_nr': 4,
  'ordine': 1,
  'text': 'ai evaluarea anuală peste o săptămână și vrei să ceri o mărire de '
          'salariu.'},
 {'obiectiv_nr': 4,
  'ordine': 2,
  'text': 'Ai preluat de jumătate de an atribuțiile unui coleg care a plecat, fără '
          'nicio schimbare de salariu.'},
 {'obiectiv_nr': 4,
  'ordine': 3,
  'text': 'Șeful îți spune: „Promovarea anul ăsta nu se poate, poate la anul.”'},
 {'obiectiv_nr': 5,
  'ordine': 1,
  'text': 'îți schimbă prioritățile de trei ori pe săptămână.'},
 {'obiectiv_nr': 5,
  'ordine': 2,
  'text': 'Șeful îți corectează e-mailurile către client după ce le-ai trimis deja, '
          'cu clientul în copie.'},
 {'obiectiv_nr': 5,
  'ordine': 3,
  'text': 'În ședințe, șeful răspunde el la întrebările adresate ție.'},
 {'obiectiv_nr': 6,
  'ordine': 1,
  'text': 'colegul cu 10 ani în firmă a predat a treia oară raportul lunar cu două '
          'zile întârziere, iar tu îl preiei pentru client.'},
 {'obiectiv_nr': 6,
  'ordine': 2,
  'text': 'Colegul cu experiență îți spune: „Lasă, că știu eu cum se face, îl trimit '
          'mâine.” E a doua oară luna asta.'},
 {'obiectiv_nr': 6,
  'ordine': 3,
  'text': 'Datele de la el vin incomplete și tu trebuie să le refaci noaptea.'},
 {'obiectiv_nr': 7,
  'ordine': 1,
  'text': 'în ședința de luni, un coleg îți taie vorba a doua oară și îți preia '
          'ideea.'},
 {'obiectiv_nr': 7,
  'ordine': 2,
  'text': 'Prezinți rezultatele trimestrului și colegul intervine: „Pe scurt, ce '
          'vrea să zică e…”'},
 {'obiectiv_nr': 7,
  'ordine': 3,
  'text': 'În call, colegul începe să vorbească peste tine chiar când ajungi la '
          'propunerea ta.'},
 {'obiectiv_nr': 8,
  'ordine': 1,
  'text': '„Tu te pricepi mai bine la Excel, fă-mi și mie tabelul până mâine.”'},
 {'obiectiv_nr': 8,
  'ordine': 2,
  'text': '„Tu ai mai făcut raportul ăsta, nu-l faci și pe al meu? Durează zece '
          'minute.”'},
 {'obiectiv_nr': 8,
  'ordine': 3,
  'text': 'Colegul îți trimite un e-mail cu șeful în copie: „X se ocupă de asta, că '
          'are mai multă experiență.” Nu v-ați înțeles așa.'},
 {'obiectiv_nr': 9,
  'ordine': 1,
  'text': 'aceeași ceartă cu colegul de la alt departament, la fiecare predare de '
          'proiect.'},
 {'obiectiv_nr': 9,
  'ordine': 2,
  'text': 'Iar ședință de predare, iar aceeași replică: „Voi nu ne dați niciodată '
          'informațiile la timp.”'},
 {'obiectiv_nr': 9,
  'ordine': 3,
  'text': 'Colegul de la alt departament îți scrie: „Din nou ne-ați încurcat '
          'planificarea.”'},
 {'obiectiv_nr': 10,
  'ordine': 1,
  'text': 'clientul cere „doar o mică modificare” care înseamnă trei zile de muncă, '
          'fără cost în plus.'},
 {'obiectiv_nr': 10,
  'ordine': 2,
  'text': 'Clientul te sună sâmbătă seara pentru o modificare „urgentă” care nu e '
          'urgentă.'},
 {'obiectiv_nr': 10,
  'ordine': 3,
  'text': 'Clientul cere încă o rundă de revizii, a patra, deși contractul prevede '
          'două.'},
 {'obiectiv_nr': 11,
  'ordine': 1,
  'text': 'la prezentare, directorul clientului întreabă de o cifră pe care n-o ai.'},
 {'obiectiv_nr': 11,
  'ordine': 2,
  'text': 'Clientul te întreabă în ședință cât costă o funcție pe care n-ați '
          'discutat-o niciodată.'},
 {'obiectiv_nr': 11,
  'ordine': 3,
  'text': 'Un specialist de la client îți pune o întrebare tehnică foarte detaliată, '
          'de față cu toată echipa lui.'},
 {'obiectiv_nr': 12,
  'ordine': 1,
  'text': 'același om a trimis a treia oară oferta cu prețuri greșite.'},
 {'obiectiv_nr': 12,
  'ordine': 2,
  'text': 'Același om din echipă a întârziat a patra oară la ședința cu clientul.'},
 {'obiectiv_nr': 12,
  'ordine': 3,
  'text': 'Omul îți spune: „Toată lumea greșește prețurile, nu doar eu.”'})
SITUATII_NOI = ({'obiectiv_nr': 1,
  'ordine': 1,
  'text': 'Vineri, la 17:00, șeful îți mai dă un raport „urgent”.',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 1,
  'ordine': 2,
  'text': 'Luni dimineață, șeful îți cere să preiei și ședința săptămânală a altui '
          'departament, „doar o lună”.',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 1,
  'ordine': 3,
  'text': 'Ai deja trei termene vineri. Șeful îți scrie pe chat: „Mai bagi și '
          'prezentarea pentru board, da?”',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 2,
  'ordine': 1,
  'text': 'După ce îți citește raportul, șeful îți spune: „Raportul tău e neglijent, '
          'mă întreb dacă postul ăsta e pentru tine.”',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 2,
  'ordine': 2,
  'text': 'După ședință, șeful îți spune: „În ultima vreme nu prea te-am văzut '
          'implicându-te în proiect.”',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 2,
  'ordine': 3,
  'text': 'În evaluarea ta anuală, șeful a scris doar atât: „Comunicarea trebuie '
          'îmbunătățită.” Acum discutați evaluarea față în față.',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 3,
  'ordine': 1,
  'text': 'Șeful îți spune că vrea rezultatele în două săptămâni și că nu îți dă '
          'oameni în plus.',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 3,
  'ordine': 2,
  'text': 'Proiectul tău s-a dublat, dar bugetul a rămas același. Înainte de '
          'comitet, ai cinci minute cu șeful.',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 3,
  'ordine': 3,
  'text': 'Colegul care te ajută la proiect pleacă trei săptămâni în concediu, chiar '
          'în perioada lansării. Mergi la șef să vorbiți despre asta.',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 4,
  'ordine': 1,
  'text': 'Peste o săptămână ai evaluarea anuală și vrei să îi ceri șefului o mărire '
          'de salariu. Azi ai câteva minute cu el.',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 4,
  'ordine': 2,
  'text': 'De jumătate de an faci și treaba unui coleg care a plecat, fără nicio '
          'schimbare de salariu. Ai cerut o discuție cu șeful ca să aduci vorba '
          'despre asta.',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 4,
  'ordine': 3,
  'text': 'Aduci vorba despre promovare, iar șeful îți răspunde: „Promovarea anul '
          'ăsta nu se poate, poate la anul.”',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 5,
  'ordine': 1,
  'text': 'Șeful îți schimbă prioritățile de trei ori pe săptămână. Azi aveți o '
          'discuție între patru ochi și vrei să aduci vorba despre asta.',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 5,
  'ordine': 2,
  'text': 'Șeful îți corectează e-mailurile către client după ce le-ai trimis deja, '
          'cu clientul în copie. Azi aveți o discuție între patru ochi.',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 5,
  'ordine': 3,
  'text': 'În ședințe, șeful răspunde în locul tău la întrebările puse ție. S-a '
          'întâmplat și azi, iar după ședință rămâneți doar voi doi.',
  'rol_dativ': 'șefului'},
 {'obiectiv_nr': 6,
  'ordine': 1,
  'text': 'Un coleg cu zece ani în firmă ți-a predat a treia oară raportul lunar cu '
          'două zile de întârziere, iar tu ai nevoie de el ca să lucrezi mai departe '
          'pentru client.',
  'rol_dativ': 'colegului'},
 {'obiectiv_nr': 6,
  'ordine': 2,
  'text': 'Îi amintești unui coleg cu experiență că raportul lui întârzie, iar el '
          'îți spune: „Lasă, că știu eu cum se face, îl trimit mâine.” E a doua oară '
          'luna asta.',
  'rol_dativ': 'colegului'},
 {'obiectiv_nr': 6,
  'ordine': 3,
  'text': 'Datele pe care ți le trimite un coleg mai vechi vin incomplete și ajungi '
          'să le refaci noaptea. Azi s-a întâmplat din nou.',
  'rol_dativ': 'colegului'},
 {'obiectiv_nr': 7,
  'ordine': 1,
  'text': 'În ședința de luni, un coleg îți taie vorba a doua oară și îți preia '
          'ideea.',
  'rol_dativ': 'colegului'},
 {'obiectiv_nr': 7,
  'ordine': 2,
  'text': 'Prezinți rezultatele trimestrului, iar un coleg intervine: „Pe scurt, ce '
          'vrea să zică e…”',
  'rol_dativ': 'colegului'},
 {'obiectiv_nr': 7,
  'ordine': 3,
  'text': 'Într-un call, un coleg începe să vorbească peste tine exact când ajungi '
          'la propunerea ta.',
  'rol_dativ': 'colegului'},
 {'obiectiv_nr': 8,
  'ordine': 1,
  'text': 'Un coleg îți spune: „Tu te pricepi mai bine la Excel, fă-mi și mie '
          'tabelul până mâine.”',
  'rol_dativ': 'colegului'},
 {'obiectiv_nr': 8,
  'ordine': 2,
  'text': 'Un coleg vine la biroul tău: „Tu ai mai făcut raportul ăsta, nu-l faci și '
          'pe al meu? Durează zece minute.”',
  'rol_dativ': 'colegului'},
 {'obiectiv_nr': 8,
  'ordine': 3,
  'text': 'Un coleg îți trimite un e-mail, cu șeful în copie, în care scrie că de '
          'sarcina lui te ocupi tu, „că ai mai multă experiență”. Nu v-ați înțeles '
          'așa.',
  'rol_dativ': 'colegului'},
 {'obiectiv_nr': 9,
  'ordine': 1,
  'text': 'La fiecare predare de proiect ajungi la aceeași ceartă cu un coleg de la '
          'alt departament. Azi e din nou predare și discuția pornește la fel.',
  'rol_dativ': 'colegului de la alt departament'},
 {'obiectiv_nr': 9,
  'ordine': 2,
  'text': 'E din nou ședință de predare, iar colegul de la alt departament îți '
          'spune, ca de fiecare dată: „Voi nu ne dați niciodată informațiile la '
          'timp.”',
  'rol_dativ': 'colegului de la alt departament'},
 {'obiectiv_nr': 9,
  'ordine': 3,
  'text': 'Un coleg de la alt departament îți scrie: „Din nou ne-ați încurcat '
          'planificarea.”',
  'rol_dativ': 'colegului de la alt departament'},
 {'obiectiv_nr': 10,
  'ordine': 1,
  'text': 'Clientul îți cere „doar o mică modificare”, care înseamnă trei zile de '
          'muncă, fără cost în plus.',
  'rol_dativ': 'clientului'},
 {'obiectiv_nr': 10,
  'ordine': 2,
  'text': 'Clientul te sună sâmbătă seara pentru o modificare „urgentă”, care nu e '
          'urgentă.',
  'rol_dativ': 'clientului'},
 {'obiectiv_nr': 10,
  'ordine': 3,
  'text': 'Clientul îți cere încă o rundă de revizii, a patra, deși contractul '
          'prevede două.',
  'rol_dativ': 'clientului'},
 {'obiectiv_nr': 11,
  'ordine': 1,
  'text': 'Ții o prezentare la client, iar directorul clientului te întreabă de o '
          'cifră pe care n-o ai.',
  'rol_dativ': 'directorului clientului'},
 {'obiectiv_nr': 11,
  'ordine': 2,
  'text': 'În ședință, clientul te întreabă cât costă o funcție pe care n-ați '
          'discutat-o niciodată.',
  'rol_dativ': 'clientului'},
 {'obiectiv_nr': 11,
  'ordine': 3,
  'text': 'Un specialist de la client îți pune o întrebare tehnică foarte detaliată, '
          'de față cu toată echipa lui.',
  'rol_dativ': 'specialistului de la client'},
 {'obiectiv_nr': 12,
  'ordine': 1,
  'text': 'Același om din echipa ta a trimis a treia oară oferta cu prețuri greșite. '
          'L-ai chemat să vorbiți.',
  'rol_dativ': 'omului din echipa ta'},
 {'obiectiv_nr': 12,
  'ordine': 2,
  'text': 'Același om din echipa ta a întârziat a patra oară la ședința cu clientul. '
          'Acum vorbiți între patru ochi.',
  'rol_dativ': 'omului din echipa ta'},
 {'obiectiv_nr': 12,
  'ordine': 3,
  'text': 'Îi spui omului din echipa ta că a greșit din nou prețurile, iar el îți '
          'răspunde: „Toată lumea greșește prețurile, nu doar eu.”',
  'rol_dativ': 'omului din echipa ta'})

_SCHIMBA = (
    "UPDATE practice_daily_situations AS s SET text = :nou, role_dative = :rol, "
    "updated_at = now() FROM practice_objectives AS o WHERE o.id = s.objective_id "
    "AND o.catalog = :catalog AND o.order_index = :nr AND s.order_index = :ordine "
    "AND s.text = :vechi"
)
_INAPOI = (
    "UPDATE practice_daily_situations AS s SET text = :vechi, role_dative = NULL, "
    "updated_at = now() FROM practice_objectives AS o WHERE o.id = s.objective_id "
    "AND o.catalog = :catalog AND o.order_index = :nr AND s.order_index = :ordine "
    "AND s.text = :nou"
)


def _perechi() -> list[tuple[dict, str]]:
    vechi = {(s["obiectiv_nr"], s["ordine"]): s["text"] for s in SITUATII_VECHI}
    return [(s, vechi[(s["obiectiv_nr"], s["ordine"])]) for s in SITUATII_NOI]


def upgrade() -> None:
    op.add_column(
        "practice_daily_situations", sa.Column("role_dative", sa.Text(), nullable=True)
    )
    for s, vechi in _perechi():
        op.execute(sa.text(_SCHIMBA).bindparams(
            nou=s["text"], rol=s["rol_dativ"], catalog=CATALOG, nr=s["obiectiv_nr"],
            ordine=s["ordine"], vechi=vechi,
        ))
    op.execute(sa.text(
        "DO $$ BEGIN IF (SELECT count(*) FROM practice_daily_situations s "
        "JOIN practice_objectives o ON o.id = s.objective_id "
        "WHERE o.catalog = 'comunicare-asertiva' AND s.role_dative IS NOT NULL) <> 36 THEN "
        "RAISE EXCEPTION 'situatiile zilei: trebuiau 36 schimbate'; END IF; END $$"
    ))


def downgrade() -> None:
    for s, vechi in _perechi():
        op.execute(sa.text(_INAPOI).bindparams(
            nou=s["text"], catalog=CATALOG, nr=s["obiectiv_nr"], ordine=s["ordine"], vechi=vechi,
        ))
    op.execute(sa.text(
        "DO $$ BEGIN IF (SELECT count(*) FROM practice_daily_situations s "
        "JOIN practice_objectives o ON o.id = s.objective_id "
        "WHERE o.catalog = 'comunicare-asertiva' AND s.role_dative IS NOT NULL) <> 0 THEN "
        "RAISE EXCEPTION 'situatiile zilei: trebuiau 36 intoarse'; END IF; END $$"
    ))
    op.drop_column("practice_daily_situations", "role_dative")
