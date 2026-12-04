"""Read the team's editorial Markdown as short, traceable RAG records."""
import re

DOMAINS={'1':('tech','Technologies'),'2':('sante','Santé'),'3':('energie','Énergie'),
         '4':('transport','Transport'),'5':('societe','Société')}
NASA_LANDING='https://science.nasa.gov/image-article/apod-2015-december-28-falcon-9-first-stage-landing/'


def read_national_corpus(path):
    text=path.read_text(encoding='utf-8-sig')
    entries=[]
    for section in re.finditer(r'^# ([1-5])\. ([^\n]+)\n(.*?)(?=^# |\Z)',text,re.M|re.S):
        domain,theme=DOMAINS[section[1]]
        body=section[3]
        for group in re.finditer(r'^## (10 exploits réalisés[^\n]*|5 exploits futurs[^\n]*)\n(.*?)(?=^## |\Z)',body,re.M|re.S):
            kind='fiction' if group[1].startswith('5 ') else 'history'
            for item in re.finditer(r'^\s*(\d+)\.\s+\*\*(.*?)\*\*(.*?)(?=^\s*\d+\.\s+\*\*|^---|\Z)',group[2],re.M|re.S):
                heading=' '.join(item[2].split()).rstrip(': ')
                date,title=heading.split(' --- ',1)
                dates=[int(year) for year in re.findall(r'20\d{2}',date)]
                if not dates:
                    raise ValueError('Date absente du corpus national.')
                content=' '.join(item[3].split())
                correction=None;urls=[]
                if domain=='tech' and kind=='history' and int(item[1])==5:
                    correction=('Précision historique : Blue Origin a fait atterrir New Shepard après un vol suborbital en novembre 2015. '
                        'Le premier étage de classe orbitale de Falcon 9 a atterri après une mise en orbite par SpaceX en décembre 2015. '
                        'Le texte fourni confond ces deux étapes ; ne pas attribuer le vol orbital à Blue Origin.')
                    urls=[NASA_LANDING]
                entries.append({'id':f'national-{domain}-'+('f' if kind=='fiction' else 'h')+item[1].zfill(2),
                    'year':dates[0],'year_end':dates[-1],'date_label':date.replace('--','–'),
                    'title':title,'theme':theme,'domain':domain,'summary':(correction or content)[:500],'content':content,
                    'kind':kind,'author':'Équipe Open Space · document éditorial fourni',
                    'provenance':path.name,'source_urls':urls,'editorial_note':correction,
                    'sample_memory':f"Je retiens de l’archive « {title} » : {correction or content}"})
    if len(entries)!=75:
        raise ValueError(f'Corpus national incomplet : {len(entries)} entrées au lieu de 75. Vérifier le format Markdown.')
    return {'schema_version':1,'title':'Open Space · les exploits de l’humanité, 2006–2046',
        'notice':'2006–2026 : repères historiques issus du document de l’équipe, à vérifier. Après 2026 : projections possibles, sans échéance garantie.',
        'entries':entries}
