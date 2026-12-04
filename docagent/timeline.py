"""Editorial context around approximate future horizons, never new source records."""


def nearby_contexts(entries,beginning,end):
    entries=list(entries)
    approximate=[e for e in entries if e.kind=='fiction' and e.year>2026
        and (e.year_end is None or e.year_end==e.year)
        and (e.date_label or '').strip().casefold().startswith('vers ')]
    result={}
    for year in range(max(2027,beginning),min(2046,end)+1):
        if any(e.overlaps(year,year) for e in entries):
            continue
        contexts=[]
        for entry in approximate:
            if abs(entry.year-year)!=1:
                continue
            before=year<entry.year
            phrase='commencer à se dessiner' if before else 'se prolonger'
            contexts.append({'source_id':entry.id,'year':year,'source_year':entry.year,
                'source_date':entry.date_label,'phase':'leadup' if before else 'followup',
                'label':'Amorçage possible' if before else 'Prolongement possible',
                'summary':f'En {year}, le scénario envisagé vers {entry.year} pourrait {phrase} : {entry.summary}',
                'notice':'Interprétation du projet autour d’un horizon indicatif. Cette étape n’est pas datée dans le document source et reste hypothétique.'})
        if contexts:
            result[year]=contexts
    return result
