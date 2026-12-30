"""Select between two card identities only on an actual card-selection prompt."""
def choices(menu,rank,card):
    if int(menu[rank[0],3])!=3 or int(menu[rank[0],4])!=0:
        return None
    result={}
    for idx in rank:
        if int(menu[idx,4])==0:
            result.setdefault(card(idx),idx)
    if {17473466,70488851}<=set(result)<={17473466,70488851,10266279}:
        return result
    return {}
