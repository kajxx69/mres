"""Regles institutionnelles explicites, separees de l'import Excel."""
from dataclasses import replace
from .donnees import normaliser


def sexe_normalise(v):
    s=normaliser(v)
    return 'feminin' if s in ('F','FEMININ') else 'masculin' if s in ('M','MASCULIN') else ''


def regles(cfg):
    return cfg.get('regles_formulaire',{})


def completer_formulaire(e,d,cfg,mode):
    """N'utilise le sexe que sur un dossier deja controle par l'appelant."""
    r=regles(cfg)
    if not r.get('actif'): return e
    sexe=sexe_normalise(d.sexe)
    if not sexe: raise ValueError('Sexe MESRS absent ou non reconnu')
    if e.sexe and sexe_normalise(e.sexe)!=sexe: raise ValueError('Sexe Excel/MESRS divergent')
    v=replace(e,sexe=sexe)
    if not v.civilite:
        v.civilite=r.get('civilites',{}).get(sexe,'')
    if r.get('dupliquer_contact',True): v.contact2=v.tel
    if mode=='preparer' or r.get('valeurs_administratives_confirmees'):
        if not v.situation: v.situation=r.get('situation','')
        if not v.decision: v.decision=r.get('decision','')
    return v
