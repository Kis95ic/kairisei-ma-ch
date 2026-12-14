"""Build all 60 cards from the approved final MD into an isolated resource set."""
import argparse
from collections import Counter
import csv, hashlib, io, json, shutil
from pathlib import Path
from card_mod2_descriptions import descriptions

SPEC_SHA256="1949598db3dfb74937c810a8bfc7f53bb8d1861b4dbfc9635b4b7b61eb3a5b1a"
ATTRIBUTES=("FIRE","ICE","WIND","LIGHT","DARK")
ELEMENTS=("火","冰","风","光","暗")
GUARDS=("WIND","FIRE","ICE","DARK","LIGHT")
ROUND_TABLE_TAG="20020006"
HOLY_KING_TAG="20020014"
FAMILIES=(("莫德雷德",10219001),("兰斯洛特",10219021),("高文",11001205),("崔斯坦",10219006),("欧文",10219026),("加拉哈德",11001210),("加雷斯",10219011),("贝德维尔",10219031),("卡拉德克",11001215),("帕罗米德",10219016),("珀西瓦尔",10219036),("佩里亚丝",11001220))
CARD_IDS={start+n for _,start in FAMILIES for n in range(5)}
TABLES=("card.csv","skill_player.csv","skill_role_player.csv","support_skill.csv","support_skill_role.csv")
EXPECTED_SLOTS=((4,5,4,5),(4,5,4,5),(5,5,5,5,5),(5,5),(5,5,5,5),(5,5),(5,5,5,5,5),(4,5,4,5),(5,5,5,5,5),(5,5),(5,),(2,5,5,5,5))
PASSIVE_SLOTS=((2,5),(2,5),(3,5),(3,5),(4,5),(3,5),(5,5),(4,5),(3,5),(3,5),(1,5),(3,5))
PASSIVE_HP=12000
PASSIVE_DAMAGE_LIMIT=120000
COSTS=(9,5,5,5,5,5,5,9,5,5,5,5)
DISPLAY_CALL_FAMILIES=(1,5,9,10)
# CSV column 4 selects a tooltip parameter; column 5 selects the battle producer.
THUMBNAIL_EFFECTS=(("ATTACK_AA",1),("ATTR_DEF_DOWN",2),("PARAM_LIMIT_BREAK_FIXED",1),
                   ("COVERING",1),("ATTR_CUT_ATTACK",1),("BURST_GAUGE_QUICK_UP",1),
                   ("WEAKNESS",1),("ATTACK_AA",1),("PARAM_LIMIT_BREAK_FIXED",1),
                   ("REGENERATE_FIXED",1),("ATK_UP_BY_SELF_PARAM",2),("BURST_GAUGE_QUICK_UP",1))
DOT_FUNCTIONS=("BURN","FREEZE","BLEED","ELECTRIC","POISON")
HEAT_CONDITION=("ENEMY_TRANCE_GAUGE_STATE","TRANCE")
SELF_SCALED_GROWTH=506

def require(ok,message):
    if not ok: raise ValueError(message)

def sha(raw): return hashlib.sha256(raw).hexdigest()
def read_rows(raw): return list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
def encode_rows(rows):
    stream=io.StringIO(newline="")
    csv.writer(stream,lineterminator="\n").writerows(rows)
    return stream.getvalue().encode("utf-8")
def unique_row(rows,record_id):
    matches=[r for r in rows if r and r[0]==str(record_id)]
    require(len(matches)==1,f"Expected one record {record_id}")
    return matches[0]
def replace_cards(raw,replacements,originals):
    lines=raw.splitlines(keepends=True)
    for card_id,replacement in replacements.items():
        indices=[i for i,line in enumerate(lines) if line.lstrip(b"\xef\xbb\xbf").startswith(f"{card_id},".encode())]
        require(len(indices)==1,f"Expected single-line card {card_id}")
        i=indices[0];line=lines[i]
        require(read_rows(line)==[originals[card_id]],f"Unexpected baseline {card_id}")
        ending=b"\r\n" if line.endswith(b"\r\n") else b"\n" if line.endswith(b"\n") else b""
        bom=b"\xef\xbb\xbf" if line.startswith(b"\xef\xbb\xbf") else b""
        lines[i]=bom+encode_rows([replacement]).rstrip(b"\n")+ending
    return b"".join(lines)
def growth(target,multiplier=1,max_level=99):
    require(max_level>0 and target>=0 and multiplier>0,"Invalid growth parameters")
    q=target//max_level
    return (target-max_level*q)*multiplier,q*multiplier
def level_value(target,level,multiplier=1,max_level=99):
    b,q=growth(target,multiplier,max_level)
    return b+q*level
def skill(base,skill_id,role_id,priority,description,conditions=()):
    row=base.copy()
    row[0],row[3],row[4],row[5]=str(skill_id),description,"1","1"
    row[28:49]=[""]*21
    require(len(conditions)<=2,"More than two conditions")
    for i,c in enumerate(conditions):
        require(len(c)<=6,"Too many condition parameters")
        row[36+i*6:36+i*6+len(c)]=list(map(str,c))
    row[48],row[49]=str(priority),str(role_id)
    return row
def role(template,function,target,*parameters,chain=0):
    require(len(parameters)<=10,"Too many role parameters")
    row=template.copy();row[1:8]=[""]*7
    row[8:20]=[function,target,""]+["1"]*9
    row[20:30]=list(map(str,parameters))+[""]*(10-len(parameters))
    row[30:]=[str(chain),"",""]
    return row

def heat_reduction(templates):
    return role(templates["TRANCE_GAUGE_VALUE_DOWN"],"TRANCE_GAUGE_VALUE_DOWN","ENEMY_ALL","TRANCE",20,0)

def cooperative_variants(requirement,chain4):
    # Hot and short of four chains overrides the hot two-card branch.
    return [(False,False,[]),(True,False,requirement+chain4),
            (False,True,[HEAT_CONDITION]),(True,True,requirement+[HEAT_CONDITION]),
            (False,True,[HEAT_CONDITION,("DECK_COMBO_COUNT",0,3)])]
def validate_programs(skills,roles,known_conditions,known_functions):
    require(all(n<=5 for n in Counter(r[0] for r in skills).values()),"More than five branches")
    counts=Counter(r[0] for r in roles)
    require(all(n<=5 for n in counts.values()),"More than five effects")
    require(counts.keys()=={r[49] for r in skills},"Unreferenced or missing role set")
    for row in skills:
        require(all(row[i] in known_conditions|{"","NONE"} for i in (36,42)),f"Unknown client condition {row[0]}")
        require(row[49] in counts and 1<=int(row[5])<=counts[row[49]],f"Invalid display role {row[0]}")
    require(all(r[8] in known_functions for r in roles),"Unknown client effect")
def support_ex_description(attribute, function, percent):
    attribute_name = "/".join(f"{ELEMENTS[ATTRIBUTES.index(a)]}属性" for a in attribute.split("_"))
    effect = {
        "DAMAGE_BOOST": f"伤害{percent}%上升",
        "ATK_UP_BOOST": f"伤害上升效果{percent}%上升",
        "DEF_UP_BOOST": f"防御上升效果{percent}%上升",
        "ATK_BREAK_BOOST": f"伤害下降效果{percent}%上升",
    }[function]
    return f"{attribute_name}{effect}"


def upgrade_max_ex(base, roles, new_id):
    # Keep native wording and change only the highest-tier rate.
    require(bool(roles), "Missing EX effects")
    function = roles[0][8]
    if function == "DAMAGE_BOOST":
        column, parameters = 21, ["ALL"]
    else:
        column = 23
        parameters = {
            "ATK_UP_BOOST": ["ATK", "INT"],
            "DEF_UP_BOOST": ["DEF", "MDEF"],
            "ATK_BREAK_BOOST": ["ATK", "INT"],
        }[function]
    attribute, old_rate = roles[0][25], roles[0][column]
    require(sorted(row[26] for row in roles) == sorted(parameters) and
            all(row[8] == function and row[25] == attribute and row[column] == old_rate for row in roles),
            "Unexpected support EX effects")
    require(old_rate == ("220" if function == "DAMAGE_BOOST" else "320"),
            "Unexpected maximum EX rate")
    rate = int(old_rate) + 50
    row = base.copy()
    row[0] = row[49] = str(new_id)
    old_text = f"{int(old_rate) // 10}%上升"
    new_text = f"{rate // 10}%上升"
    require(row[3].count(old_text) == 1, "Unexpected maximum EX description")
    row[3] = row[3].replace(old_text, new_text)
    updated_roles = [original.copy() for original in roles]
    for effect_row in updated_roles:
        effect_row[0], effect_row[column] = str(new_id), str(rate)
    return row, updated_roles, rate // 10

def build_programs(family,index,attr,active_base,passive_base,templates,token_id):
    attribute,guard=ATTRIBUTES[attr],GUARDS[attr]
    active_id,passive_id,call_id=93000000+index*100,93000050+index*100,93000020+index*100
    active,active_roles,passive,passive_roles=[],[],[],[]
    a,p=active_base.copy(),passive_base.copy()
    a[14]=str(COSTS[family])
    p[9]="PASSIVE";a[11]=p[11]=attribute
    if family==9: a[7]="REGENERATE"
    active_text,passive_text,call_text=descriptions(family,ELEMENTS[attr],ELEMENTS[ATTRIBUTES.index(guard)])
    def r(fn,target,*args,chain=0): return role(templates[fn],fn,target,*args,chain=chain)
    def fixed(fn,target,param,amount,turns=99,growing=False,multiplier=1):
        b,q=growth(amount,multiplier) if growing else (amount*multiplier,0)
        return r(fn,target,turns,param,1,b*1000,q*1000,0)
    def pair(fn,target,params,amount,turns=99,growing=False,multiplier=1):
        return [fixed(fn,target,x,amount,turns,growing,multiplier) for x in params]
    def scaled(fn,target,params,source,rate,per_level,turns):
        return [r(fn,target,turns,x,source,rate*10,0,per_level,0) for x in params]
    def resist(fn,amount,multiplier=1):
        b,q=growth(amount,multiplier)
        return r(fn,"ENEMY_ALL" if fn=="ATTR_DEF_DOWN" else "FRIEND_ALL",3,0,0,b,q*1000,attribute if fn=="ATTR_DEF_DOWN" else guard)
    def enchant(amount,multiplier=1):
        b,q=growth(amount,multiplier)
        return r("ENCHANT","FRIEND_ALL",3,b,1000,0,q,attribute)
    def gauge(amount): return r("BURST_GAUGE_QUICK_UP","FRIEND_ALL",amount,0)
    def gauge_or_heat(heated): return heat_reduction(templates) if heated else gauge(30)
    def bless(): return r("BLESS","SELF",4,0,1)
    def heal(amount):
        b,q=growth(amount)
        return r("HEAL_FIXED","FRIEND_ALL",b,q*1000,0,0,"MND")
    def damage(target,rate,kind="ALL"): return r("DAMAGE_BOOST",target,99,rate*10,0,0,0,attribute,kind,0,0)
    def boost(fn,target,rate,param=None):
        return r(fn,target,99,0,0,rate*10,0,attribute,*([param,0,0] if param else [0,0]))
    def counted(target,uses=10):
        return [r("DAMAGE_BOOST_COUNT2",target,3,uses,200,0,attribute,x) for x in ("PHYSICS","MAGIC")]
    dot=DOT_FUNCTIONS[attr]
    def apply_dot(turns,rate): return r(dot,"ENEMY_ALL",turns,100,0,0,0,rate*10,0,"INT")
    def attack(amount,coefficient,hits,source="ATK",chain=0,critical=150):
        b,q=growth(amount)
        return r("ATTACK_AA","ENEMY_ALL",b,q*1000,coefficient*10,0,hits,source,critical,attribute,"PHYSICS" if source=="ATK" else "MAGIC",chain=chain)
    attr_two=[("SELF_OTHER_PLAY_ATTR",attribute,1)]
    two=[("SELF_PLAY_COST_NUM",0,0,2,0)]
    chain4=[("DECK_COMBO_COUNT",4,0)]
    deck=[("SELF_MAIN_DECK_ATTR",attribute,"NULL",5)]
    round_two=[("SELF_MAIN_DECK_TAG",ROUND_TABLE_TAG,0,0,2)]
    variants=[]
    def add(effects,conditions=()): variants.append((effects,conditions,len(variants)))
    if family in (0,7):
        source,opposite=("ATK","INT") if family==0 else ("INT","ATK")
        old=templates["own_attack"]
        for mask in range(4):
            cond=([("SELF_PLAY_COST_TOTAL",15,0)] if mask&1 else [])+([("ENEMY_TRANCE_GAUGE_STATE","TRANCE")] if mask&2 else [])
            effects=[r("ATK_OP_PIERCING","SELECT",100,0)]
            if mask&1: effects.append(r("ATK_OP_DAMAGE_INCREASE","SELF",0,0,10000,0,opposite,0))
            effects += [resist("ATTR_DEF_DOWN",1200000),attack(450000,1000,7 if mask&1 else 4,source,100,int(old[26]))]
            effects += [r("TRANCE_GAUGE_VALUE_DOWN","ENEMY_ALL","TRANCE",20,0) if mask&2 else gauge(50)]
            add(effects,cond)
    elif family==1:
        for heated in (False,True):
            for n in (1,5):
                effects=[resist("ATTR_DEF_DOWN",240000,n),enchant(240000,n),gauge_or_heat(heated),r("BLESS_TURN_UP","FRIEND_ALL",1,"NULL")]
                if n==5: effects.append(bless())
                add(effects,(attr_two if n==5 else [])+([HEAT_CONDITION] if heated else []))
    elif family==2:
        for strong,heated,cond in cooperative_variants(attr_two,chain4):
            n,target=(3,"FRIEND_ALL") if strong else (1,"SELF")
            effects=pair("ATK_UP_FIXED",target,("ATK","INT"),50000,3,True,n)+pair("PARAM_LIMIT_BREAK_FIXED",target,("ATK","INT"),50000,3,True,n)
            add(effects+[gauge_or_heat(heated)],cond)
    elif family==3:
        b,q=growth(1000000)
        for count,rate in ((1,15),(2,21)):
            effects=[r("COVERING","SELF",1,900,0,"NULL","ALL"),r("ATTACK_BARRIER_APPOINT_ATTR","FRIEND_ALL",3,b,q,3,"ALL",guard)]
            effects+=scaled("DEF_UP_BY_SELF_PARAM","FRIEND_ALL",("DEF","MDEF"),"INT",rate,SELF_SCALED_GROWTH,3)+[bless()]
            add(effects,[("SELF_PLAY_COST_NUM",0,0,count,0)] if count>1 else [])
    elif family==4:
        for heated in (False,True):
            for n,rate,res in [(1,30,40000),(3,50,120000)]:
                cond=([("SELF_PLAY_COST_TOTAL",11,0)] if n==3 else [])+([HEAT_CONDITION] if heated else [])
                add([r("ATTR_CUT_ATTACK","FRIEND_ALL",1,0,rate*10,0,guard,"ALL"),enchant(400000,n),resist("ATTR_DEF_UP",res),gauge_or_heat(heated),r("DEAL_BONUS","FRIEND_ALL",4)],cond)
    elif family==5:
        for rich in (False,True):
            effects=[gauge(30)]+scaled("DEF_UP_BY_SELF_PARAM","FRIEND_ALL",("DEF","MDEF"),"ATK",15,SELF_SCALED_GROWTH,3)
            augments=counted("FRIEND_ALL")
            if rich:
                add(effects+augments[:1]+[r("CARD_TOKEN","SELECT",0,1,token_id)],[("TARGET_JOB_TYPE","MILLIONAIRE")])
            else:
                add(effects+augments)
    elif family==6:
        for strong,heated,cond in cooperative_variants(two,chain4):
            effects=[r("WEAKNESS","SELECT",99,1200,0)]+scaled("ATK_BREAK_BY_SELF_PARAM","ENEMY_ALL" if strong else "SELECT",("ATK","INT"),"INT",18 if strong else 15,SELF_SCALED_GROWTH,99)
            add(effects+[apply_dot(4,4800),gauge_or_heat(heated)],cond)
    elif family==8:
        for strong,heated,cond in cooperative_variants(attr_two,chain4):
            n=3 if strong else 1
            effects=[fixed("PARAM_LIMIT_BREAK_FIXED","FRIEND_ALL","INT",50000,3,True,n),enchant(400000,n),resist("ATTR_DEF_DOWN",400000,n),gauge_or_heat(heated),fixed("PARAM_LIMIT_BREAK_FIXED","FRIEND_ALL","ATK",50000,3,True,n)]
            add(effects,cond)
    elif family==9:
        # Deck thumbnails read the first branch: keep the unconditional base first.
        for early in (False,True):
            b,q=growth(100000,2 if early else 1)
            effects=[r("REGENERATE_FIXED","FRIEND_ALL",99,b,q*1000,0,0,"MND"),fixed("ATK_UP_FIXED","FRIEND_ALL","MAX_HP",100000,99,True),r("CRITICAL_UP","FRIEND_ALL",99,1000,0),gauge(30),bless()]
            add(effects,[("TURN",0,2)] if early else [])
    elif family==10:
        add(scaled("ATK_UP_BY_SELF_PARAM","FRIEND_ALL",("ATK","INT"),"HP",25,SELF_SCALED_GROWTH,4)+scaled("DEF_UP_BY_SELF_PARAM","FRIEND_ALL",("DEF","MDEF"),"HP",25,SELF_SCALED_GROWTH,4)+[bless()])
    elif family==11:
        for job in (None,"MERCENARY","MILLIONAIRE","THIEF","SINGER"):
            effects=[heal(200000),gauge(30)]
            if job=="MERCENARY": effects+=counted("FRIEND_ALL")
            elif job=="MILLIONAIRE": effects += [enchant(1200000),fixed("ATK_UP_FIXED","FRIEND_ALL","MAX_HP",100000,3,True)]
            elif job=="THIEF": effects+=[resist("ATTR_DEF_DOWN",1200000)]+pair("ATK_UP_FIXED","FRIEND_ALL",("ATK","INT"),250000,3,True)
            elif job=="SINGER": effects += [r("CRITICAL_DAMAGE_BOOST","FRIEND_ALL",1,150),r("CRITICAL_UP","FRIEND_ALL",1,1000,0)]
            if job in ("MERCENARY","MILLIONAIRE","SINGER"):
                effects.append(heat_reduction(templates))
            add(effects,[("TARGET_JOB_TYPE",job)] if job else [])
    def emit(rows,role_rows,base,program_id,branch,effects,conditions,priority,description,visual):
        s=skill(base,program_id,program_id+branch,priority,description if branch==0 else "",conditions)
        copies=[x.copy() for x in effects]
        for i,e in enumerate(copies):
            e[0]=s[49]
            if i==0: e[1:8],e[31]=visual[1:8],"10000"
        for i,e in enumerate(copies):
            if e[8]=="ATTACK_AA": s[4],s[5]=str(i*10+1),str(i+1);break
        rows.append(s);role_rows.extend(copies)
        return s
    require(tuple(len(x[0]) for x in variants)==EXPECTED_SLOTS[family],f"Active slots {family}")
    for v,(effects,conditions,priority) in enumerate(variants):
        s=emit(active,active_roles,a,active_id,v,effects,conditions,priority,active_text,templates["active_visual"])
        function,parameter=THUMBNAIL_EFFECTS[family]
        display_index=next(i for i,e in enumerate(effects) if e[8]==function)
        s[4],s[5]=str(display_index*10+parameter),str(display_index+1)
    call_effects=None
    if family==1:
        call_effects=[attack(100000,800,7)]+scaled("ATK_UP_BY_SELF_PARAM","SELF",("ATK","INT"),"HP",25,60,3)
        call_effects += [apply_dot(3,1600),r("DOT_VALUE_UP","ENEMY_ALL",1,200,0,0,0,dot)]
    elif family==3: call_effects=[gauge(30),r("DEAL_BONUS","FRIEND_ALL",4)]+counted("FRIEND_ALL")+[heat_reduction(templates)]
    elif family==5:
        old=templates["token_attack"]
        call_effects=[attack(350000,2500,4,chain=int(old[30] or 0),critical=int(old[26]))]+scaled("DEF_UP_BY_SELF_PARAM","FRIEND_ALL",("DEF","MDEF"),"ATK",18,SELF_SCALED_GROWTH,3)+counted("FRIEND_ALL")
    elif family==9: call_effects=pair("ATK_UP_FIXED","FRIEND_ALL",("ATK","INT"),100000,4,True)+pair("PARAM_LIMIT_BREAK_FIXED","FRIEND_ALL",("ATK","INT"),100000,4,True)+[gauge(30)]
    elif family==10: call_effects=[heal(100000)]+pair("PARAM_LIMIT_BREAK_FIXED","FRIEND_ALL",("ATK","INT"),100000,4,True)+[fixed("ATK_UP_FIXED","FRIEND_ALL","MAX_HP",100000,4,True),gauge(30)]
    if call_effects:
        # Attack CALLs need a slash producer and attack priority, not the parent's buff animation.
        c=(templates["call_skill"] if family in (1,5) else a).copy()
        c[1]=FAMILIES[family][0]+("衍生卡" if family==5 else "祝福")
        c[2],c[12]=a[2],a[12]
        c[7]={1:"ATTACK",3:"PER_SUCCESS",5:"ATTACK",9:"PARAM_UP",10:"HEAL"}[family]
        c[10],c[13],c[14],c[19]=("ATTACK","PHYSICS","7","ENEMY_ALL") if family==5 else ("SUPPORT","MAGIC","0","SELF")
        if family==1: c[10],c[13],c[19]="ATTACK","PHYSICS","ENEMY_ALL"
        visual=templates["call_visual"] if family in (1,5) else templates["active_visual"]
        s=emit(active,active_roles,c,call_id,0,call_effects,[],0,call_text,visual)
        if family!=5: s[28:36]=["USER_ATTACK_END" if family==1 else "ENEMY_ACTION_END","4","SELF_OTHER_PLAY_ATTR",attribute,"2","","",""]
        if family==3: s[30:36]=["SELF_PLAY_COST_NUM","0","0","2","0",""]
        if family in (9,10):
            hot_effects=call_effects.copy()
            hot_effects[-1]=heat_reduction(templates)
            emit(active,active_roles,c,call_id,1,hot_effects,[HEAT_CONDITION],1,"",visual)
        if family in DISPLAY_CALL_FAMILIES:
            # Native cards mirror CALL roles behind RANDOM 0 for parent tooltip values.
            require(len(variants)<5,"No slot for native CALL display branch")
            emit(active,active_roles,a,active_id,len(variants),call_effects,[("RANDOM",0)],0,"",templates["active_visual"])
    def cost_discount(minimum_cost,amount):
        return r("NEED_COST_DOWN","SELF",99,amount,"ALL","NULL","NULL",0,minimum_cost,0,0)

    hp_bonus=fixed("ATK_UP_FIXED","FRIEND_ALL","MAX_HP",PASSIVE_HP)
    team_damage_limits=pair("PARAM_LIMIT_BREAK_FIXED","FRIEND_ALL",("ATK","INT"),PASSIVE_DAMAGE_LIMIT)
    passive_variants=[]
    for strong in (False,True):
        target="FRIEND_ALL" if strong else "SELF"
        conditions=round_two if family in (2,5,8,11) else deck
        if family==0:
            effects=[damage("FRIEND_ALL",15),cost_discount(4,1)]
            if strong: effects += [cost_discount(9,2),*team_damage_limits]
        elif family==1:
            effects=pair("PARAM_LIMIT_BREAK_FIXED",target,("ATK","INT"),PASSIVE_DAMAGE_LIMIT)
            if strong:
                effects += [boost("ATK_UP_BOOST","FRIEND_ALL",20,x) for x in ("ATK","INT")]
                effects.append(damage("FRIEND_ALL",15))
        elif family==2:
            effects=[damage(target,15 if strong else 6)]+[boost("ATK_UP_BOOST",target,20 if strong else 10,x) for x in ("ATK","INT")]
            if strong: effects += [gauge(15),hp_bonus]
        elif family==3:
            effects=[r("BEGINNING_DRAW","SELF")]+[boost("DEF_UP_BOOST",target,20 if strong else 9,x) for x in ("DEF","MDEF")]
            if strong:
                effects += [r("DAMAGE_CUT2","FRIEND_ALL",99,0,0,100,0,guard,"ALL",0,0),
                            damage("FRIEND_ALL",15)]
        elif family==4:
            effects=pair("DEF_UP_FIXED","FRIEND_ALL",("DEF","MDEF"),30000 if strong else 15000)
            effects += [boost("DEF_UP_BOOST","FRIEND_ALL",20 if strong else 10,x) for x in ("DEF","MDEF")]
            if strong: effects.append(r("GUTS","FRIEND_ALL",99,1,30))
        elif family==5:
            effects=[damage("FRIEND_ALL",15 if strong else 10,"ALL" if strong else "PHYSICS"),cost_discount(4,1),cost_discount(9,2)]
            if strong:
                effects += [r("GUARD_BREAK_CUT","FRIEND_ALL",99,0,0,150,0,x) for x in ("DEF","MDEF")]
        elif family==6:
            effects=[r("BEGINNING_DRAW","SELF"),cost_discount(4,1),cost_discount(9,2)]
            effects += [boost("ATK_BREAK_BOOST",target,20 if strong else 6,x) for x in ("ATK","INT")]
        elif family==7:
            effects=[*team_damage_limits,damage("FRIEND_ALL",15),boost("ATK_UP_BOOST",target,20,"INT")]
            if strong:
                effects.append(boost("ATTR_DEF_DOWN_BOOST","FRIEND_ALL",100))
        elif family==8:
            effects=[damage("FRIEND_ALL",15 if strong else 10,"ALL" if strong else "MAGIC")]
            effects += [boost("ATK_BREAK_BOOST","FRIEND_ALL",20 if strong else 10,x) for x in ("ATK","INT")]
            if strong: effects += [boost("ATTR_DEF_DOWN_BOOST","FRIEND_ALL",100),hp_bonus]
        elif family==9:
            effects=[r("BEGINNING_DRAW","SELF"),cost_discount(4,1),cost_discount(9,2)]
            if strong: effects += [hp_bonus,damage("FRIEND_ALL",15)]
        elif family==10:
            effects=[damage("FRIEND_ALL",15)]
            if strong:
                effects += [boost("ATK_UP_BOOST","FRIEND_ALL",20,x) for x in ("ATK","INT")]
                effects.extend(team_damage_limits)
        elif family==11:
            effects=[gauge(15),damage("FRIEND_ALL",15),hp_bonus]
            if strong: effects += [r("ATK_BREAK_CUT","FRIEND_ALL",99,0,0,150,0,x) for x in ("ATK","INT")]
        passive_variants.append((effects,conditions if strong else []))
    require(tuple(len(effects) for effects,_ in passive_variants)==PASSIVE_SLOTS[family],f"Passive slots {family}")
    for branch,(effects,conditions) in enumerate(passive_variants):
        emit(passive,passive_roles,p,passive_id,branch,effects,conditions,branch,passive_text,templates["passive_visual"])
    return active,active_roles,passive,passive_roles,call_id if call_effects else 0

def build(source,output,spec_path):
    spec_raw=spec_path.read_bytes()
    require(sha(spec_raw)==SPEC_SHA256,"Final MD changed; review and update generator")
    source,output=source.resolve(),output.resolve()
    require(not output.exists() and not output.is_relative_to(source) and not source.is_relative_to(output),"Output must be new and outside source")
    manifest_raw=(source/"resource-set.json").read_bytes();manifest=json.loads(manifest_raw)
    card_path=Path(manifest["entrypoints"]["cn-combat-card-master"]);battle_path=Path(manifest["entrypoints"]["cn-combat-master-root"])
    paths={name:card_path if name=="card.csv" else battle_path/name for name in TABLES}
    for path in paths.values(): require(not path.is_absolute() and ".." not in path.parts and (source/path).resolve().is_relative_to(source),"Unsafe resource path")
    original={name:(source/path).read_bytes() for name,path in paths.items()}
    tables={name:read_rows(raw) for name,raw in original.items()}
    all_skills=tables["skill_player.csv"]+tables["support_skill.csv"]
    all_roles=tables["skill_role_player.csv"]+tables["support_skill_role.csv"]
    additions={name:[] for name in TABLES[1:]};replacements,old_cards,cards={},{},[]
    ex_programs={}
    for family,(_,start) in enumerate(FAMILIES):
        for attr in range(5):
            card_id=start+attr;index=family*5+attr;card=unique_row(tables["card.csv"],card_id)
            require(not card[39].startswith("93"),"Input already has final patch")
            active=next(r for r in tables["skill_player.csv"] if r[0]==card[39])
            passive=next(r for r in tables["support_skill.csv"] if r[0]==card[46])
            own_ids={r[49] for r in tables["skill_player.csv"] if r[0]==card[39]}
            own=[r for r in tables["skill_role_player.csv"] if r[0] in own_ids]
            templates={r[8]:r for r in reversed(all_roles) if len(r)>=33}
            templates["active_visual"]=own[0]
            templates["passive_visual"]=next(r for r in tables["support_skill_role.csv"] if r[0]==passive[49])
            if family in (0,7): templates["own_attack"]=next(r for r in own if r[8]=="ATTACK_AA")
            token_id=0
            if family==5:
                token_id=int(next(r for r in own if r[8]=="CARD_TOKEN")[22])
            if family in (1,5):
                native_card=unique_row(tables["card.csv"],11001210+attr)
                call=next(r for r in tables["skill_player.csv"] if r[0]==native_card[44])
                call_roles=[r for r in tables["skill_role_player.csv"] if r[0]==call[49]]
                templates["call_skill"],templates["call_visual"]=call,call_roles[0]
                templates["token_attack"]=next(r for r in call_roles if r[8]=="ATTACK_AA")
            programs=build_programs(family,index,attr,active,passive,templates,token_id)
            for name,rows in zip(TABLES[1:],programs[:4]): additions[name].extend(rows)
            ex_source = card[43]
            if ex_source not in ex_programs:
                ex_id = 94000000 + len(ex_programs)
                original_ex = unique_row(tables["support_skill.csv"], ex_source)
                original_roles = [r for r in tables["support_skill_role.csv"] if r[0] == original_ex[49]]
                ex_skill, ex_roles, ex_percent = upgrade_max_ex(original_ex, original_roles, ex_id)
                additions["support_skill.csv"].append(ex_skill)
                additions["support_skill_role.csv"].extend(ex_roles)
                ex_programs[ex_source] = (ex_id, ex_percent)
            ex_id, ex_percent = ex_programs[ex_source]
            updated=card.copy();updated[39],updated[46]=programs[0][0][0],programs[2][0][0]
            updated[43] = str(ex_id)
            if family != 7:
                # Clone shared ordinary skills before changing their cost or text.
                normal=unique_row(tables["skill_player.csv"],card[38]).copy()
                normal_id=str(93000010+index*100)
                for original_role in tables["skill_role_player.csv"]:
                    if original_role[0]==normal[49]:
                        normal_role=original_role.copy();normal_role[0]=normal_id
                        additions["skill_role_player.csv"].append(normal_role)
                normal[0]=normal[49]=normal_id
                if family != 0:
                    normal[14] = str(COSTS[family])
                normal[3] = (normal[3].removesuffix("<br>初始抽牌")
                             .replace("全防御提升{1}点", "提升{1}点全防御")
                             .replace("魔法伤害提升{1}点", "提升{1}点魔法伤害"))
                additions["skill_player.csv"].append(normal)
                updated[38]=normal_id
            if programs[4]: updated[44]=str(programs[4])
            if family in (1,2,4,5,7,8,10,11):
                require(updated[68] in ("20020001","20020010"),f"Unexpected restriction tag {card_id}");updated[68]="20020010"
            replacements[card_id],old_cards[card_id]=updated,card
            cards.append({"card_id":card_id,"family":family,"attribute":ATTRIBUTES[attr],"skill_id":int(updated[39]),"passive_id":int(updated[46]),"call_id":programs[4],"token_id":token_id,"ex_source_skill_id":int(ex_source),"ex_skill_id":ex_id,"ex_max_percent":ex_percent,"active_slots":list(EXPECTED_SLOTS[family]),"passive_slots":list(PASSIVE_SLOTS[family])})
    require(len(ex_programs)==20,"Expected twenty shared EX variants across sixty cards")
    new_ids={r[0] for rows in additions.values() for r in rows}
    require(not new_ids & {r[0] for r in all_skills+all_roles if r},"Generated ID collision")
    known_conditions={r[i] for r in all_skills if len(r)>=50 for i in (36,42)}
    validate_programs(additions["skill_player.csv"]+additions["support_skill.csv"],additions["skill_role_player.csv"]+additions["support_skill_role.csv"],known_conditions,{r[8] for r in all_roles if len(r)>=33})
    changed={"card.csv":replace_cards(original["card.csv"],replacements,old_cards)}
    for name,rows in additions.items():
        raw=original[name];changed[name]=raw+(b"\n" if raw and not raw.endswith(b"\n") else b"")+encode_rows(rows)
    inventory={f["path"]:f for f in manifest["files"]}
    for name,relative in paths.items():
        entry=inventory[relative.as_posix()]
        require(entry["sha256"]==sha(original[name]) and entry["bytes"]==len(original[name]),f"Baseline checksum mismatch {name}")
    receipt={"schema":2,"scope":"Final 60 cards; full-battle single-use Owen GUTS; no deferred cards","spec_sha256":SPEC_SHA256,"source_resource_set":str(source),"cards":cards,"preserved_card_ids":[],"deferred_card_ids":[],"new_ids":sorted(map(int,new_ids)),"files":{}}
    for folder in dict.fromkeys([card_path.parent,battle_path]): shutil.copytree(source/folder,output/folder,dirs_exist_ok=True)
    for name,relative in paths.items():
        data=changed[name];backup=output/"backup"/relative;backup.parent.mkdir(parents=True,exist_ok=True);backup.write_bytes(original[name]);(output/relative).write_bytes(data)
        require((output/relative).read_bytes()==data,"Read-back failed")
        inventory[relative.as_posix()].update(bytes=len(data),sha256=sha(data))
        receipt["files"][relative.as_posix()]={"before_sha256":sha(original[name]),"after_sha256":sha(data),"bytes":len(data)}
    (output/"backup/resource-set.json").write_bytes(manifest_raw)
    (output/"resource-set.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (output/"patch.json").write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return receipt

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resource-set",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--spec",type=Path,default=Path(__file__).resolve().parents[1]/"docs/CARD_MODDING_2.md")
    args=parser.parse_args();result=build(args.resource_set,args.output,args.spec)
    print(json.dumps({"output":str(args.output),"cards":len(result["cards"]),"spec_sha256":result["spec_sha256"]},ensure_ascii=False))
