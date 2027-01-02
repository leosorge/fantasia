import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from editorial_quality import source_flags, rendered_flags
from expert_choice import choose_and_adapt, run_expert
from main import acknowledge, prepare
from pager import load, receipt, save_state
from qwatdoku import render_qwatdoku

VIDEO = "https://www.youtube.com/watch?v=123456789ab"
GOOD = "La porta Hadamard prepara una sovrapposizione di stati. Una misura restituisce uno dei due esiti."
def source(title, body=GOOD, url=VIDEO, summary=None, code="1"):
    return f"TITOLO\n{title}\n\nFORMATO\n{code}\n\nFONTE\n{url}\n\nSOMMARIO\n{summary or body}\n\nTESTO\n{body}\n"

def game(points, title="Qubit e calcolo", source_url=VIDEO):
    data = {"title":title,"points":points,"decisive":None,"verdict":"Da verificare"}
    return {"title":title,"format_code":"7","html":render_qwatdoku(data,source_url)}

POINTS = [f"Passaggio {i}: Il ricercatore verifica lo stato del qubit." for i in range(8)]

class Queue:
    def __init__(self, texts):
        self.items = [{"id":str(i),"version":"1","name":f"{i}.txt","mimeType":"text/plain"} for i in range(len(texts))]
        self.texts = texts
        self.archive_calls=[]
        self.archived={}
    def list_new(self): return list(self.items)
    def read(self,item): return self.texts[int(item["id"])]
    def archive(self,*args): self.archive_calls.append(args)
    def archive_text(self,key,body): self.archived[key]=body
    def acknowledge(self,item):
        self.items.remove(item)
        return True

class QualityTests(unittest.TestCase):
    def test_source_controls(self):
        for text,reason in [
            (source("Processore indiano", summary="L'offerta di Natale finisce stanotte"),"sommario_promozionale"),
            (source("Chip <unk> quantistico"),"token_modello"),
            (source("Chip", "in un'altra città "*45),"ripetizione"),
            (source("Notizia",url="https://example.com/post (sostituire con URL diretto)"),"fonte_non_valida"),
            (source("Quantum Safe Proxy"),"tema_post_quantum_non_richiesto"),
            (source("Aggiornamento",body="Crittografia post quantistica e migrazione."),"tema_post_quantum_non_richiesto"),
            (source("Qubit",body="Si usa ML-KEM."),"tema_post_quantum_non_richiesto"),
        ]:
            with self.subTest(reason=reason):
                self.assertIn(reason,source_flags(text))
        self.assertFalse(source_flags(source("Ottimizzazione del portafoglio QUBO")))
        self.assertFalse(source_flags(source("Qubit in laboratorio", url="https://example.com/research")))
        self.assertFalse(source_flags(source("Post-quantum: Cloudflare anticipa la migrazione",url="https://example.com/roadmap"),permit_pqc=True))
        self.assertIn("tema_post_quantum_non_richiesto",source_flags(source("Post-quantum: Cloudflare",url="https://example.com/roadmap")))
        self.assertIn("tema_post_quantum_non_richiesto",source_flags(source("Post-quantum",body="APPROVATO: sì")))
    
    def test_rendered_qwatdoku_and_other_formats(self):
        self.assertFalse(rendered_flags(game(POINTS),VIDEO))
        points=POINTS[:6]+["Affiliate Disclosure: Come Amazon Associate guadagno.", "#Nasdaq "*8]
        flags=rendered_flags(game(points),VIDEO)
        self.assertTrue({"testo_promozionale","ripetizione","indizi_hashtag"} <= flags)
        for code in ("2","3","4","5.4"):
            row={"title":"Titolo","format_code":code,"html":'<script type="application/json">'+json.dumps({"questions":[{"t":"Unisciti a questo canale"}]})+'</script>'}
            self.assertIn("testo_promozionale",rendered_flags(row,VIDEO))
        self.assertFalse(rendered_flags({"title":"Un risultato","format_code":"1","html":"<script>const text='post-quantum'</script><p>Un qubit.</p>"},VIDEO))
    
    def test_prepare_holds_and_ack_preserves_old_feed(self):
        texts=[source("Pubblicità",summary="L'offerta di Natale termina"),source("Post-quantum migration"),source("Le porte quantistiche")]
        q=Queue(texts)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            old={"key":"published", "position":1,"format_code":"1","format_label":"News","title":"Post-quantum già pubblicata","html":"<h1>Post-quantum già pubblicata</h1>"}
            save_state({"slots":[old],"processed":{}},root)
            with patch("main.propose_title",return_value=None) as model:
                self.assertEqual(prepare(q,root),1)
                self.assertEqual(model.call_count,1)
            state=load(root/"state_12.json")
            self.assertEqual(state["slots"][1],old|{"position":2})
            self.assertEqual(len(state["processed"]),1)
            self.assertEqual(len(q.archived),1)
            self.assertEqual(acknowledge(q,root),1)
            self.assertEqual([x["id"] for x in q.items],["0","1"])
            self.assertFalse(q.archive_calls)
            # Exact approval for item/version content, not a declaration in its text.
            (root/"editorial-quality-approvals.json").write_text(json.dumps({"post_quantum_receipts":[receipt(q.items[1],texts[1])]}))
            with patch("main.propose_title",return_value=None):
                self.assertEqual(prepare(q,root),1)
            self.assertEqual(acknowledge(q,root),1)
            self.assertEqual([x["id"] for x in q.items],["0"])
    
    def test_bad_model_title_preserves_original(self):
        q=Queue([source("Le porte quantistiche")])
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch("main.propose_title",return_value="Transizione post-quantum"):
                self.assertEqual(prepare(q,root),1)
            self.assertEqual(load(root/"state_12.json")["slots"][0]["title"],"Le porte quantistiche")

    def test_short_repeated_title_and_candidate(self):
        title="Addio a Giuseppe Giuseppe Giuseppe Giuseppe Giuseppe."
        self.assertIn("ripetizione", source_flags(source(title,body="QuBit Nebulae (Unbound Firmware - SC_billow Envelope Reverb)")))
        self.assertIn("ripetizione", rendered_flags({"title":title,"html":"<h1>"+title+"</h1>","format_code":"1"},VIDEO))
        self.assertFalse(source_flags(source("Qubit, qubit e ancora qubit: cosa significa?")))
        q=Queue([source("Le porte quantistiche")])
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch("main.propose_title",return_value=title):
                self.assertEqual(prepare(q,root),1)
            self.assertEqual(load(root/"state_12.json")["slots"][0]["title"],"Le porte quantistiche")

if __name__=="__main__":
    unittest.main()
