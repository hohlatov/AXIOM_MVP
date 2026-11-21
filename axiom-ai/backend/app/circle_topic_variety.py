"""Share checked circle variants with their matching focused routes."""
from .triangle_layout import vary_layout


def extend_topics(cards, branches, titles, branch_titles, revision, variety):
    def belongs(c, branch, sid):
        source=c['skill_id']
        form=c['circle_form']
        text=c['statement']
        if branch=='angles':
            if sid=='10.4.2.s2':return source==sid
            if sid=='10.4.2.s3':return source=='10.4.2.s2' and form in (0,1,3)
            if sid=='10.4.2.s4':return source=='10.4.2.s3'
        if branch in ('tangent','chords'):
            return source==sid
        if branch=='polygons':
            if sid=='10.4.1.inscribed_circumscribed':return source=='10.4.2.s4'
            if sid=='10.4.1.incircle':
                return source=='10.4.3.s3' or (source=='10.4.1.inscribed_circumscribed' and 'вписана окружность' in text)
            if sid=='10.4.1.circumradius':
                return source=='10.4.1.inscribed_circumscribed' and ('вписан в окружность' in text)
        return False

    guided=[c for c in cards.values() if c.get('geometry_number')==16 and c.get('geometry_branch')=='varied']
    seen={(c.get('geometry_branch'),c['skill_id'],c['difficulty'],c['statement']) for c in cards.values() if c.get('geometry_number')==16}
    for branch,stages in branches.items():
        for sid,_ in stages:
            for c in guided:
                if not belongs(c,branch,sid):continue
                key=(branch,sid,c['difficulty'],c['statement'])
                if key in seen:continue
                seen.add(key)
                ident=f"{c['id']}:{branch}:{sid.rsplit('.',1)[-1]}"
                cards[ident]={**c,'id':ident,'bank_task_id':ident,'skill_id':sid,
                              'skill':titles[sid],'subtopic':titles[sid],'subtopic_id':sid.rsplit('.',1)[0],
                              'topic':branch_titles[branch],'geometry_branch':branch,'practice_revision':revision,
                              'circle_lesson_skill_id':c['skill_id'],
                              'geometry_family':f"shared:{c['skill_id']}:{c['circle_form']}"}
    # These stages have no direct equivalent in the general route.
    for branch,sid in (('angles','10.4.2.radii'),('chords','10.4.1.chord_central'),('tangent','10.4.3.s4')):
        for level in (1,2,3):
            for i in range(12):
                text,value,g,plan,form=focused_variant(sid,level,i,variety)
                text,plan,g=vary_layout(level,i,text,plan,g,vertex_pattern='A-FHKLMOPQT')
                ident=f'kb:{sid.rsplit(".",1)[0]}:P16T-{sid.rsplit(".",1)[-1]}-{level}-{i:02}'
                cards[ident]=dict(id=ident,bank_task_id=ident,source='knowledge_bank',topic=branch_titles[branch],
                    subtopic=titles[sid],subtopic_id=sid.rsplit('.',1)[0],skill_id=sid,skill=titles[sid],
                    difficulty=level,statement=text,answer=str(value),answer_type='number',solution=' '.join(plan),
                    graph_spec=g,requires_solution=False,requires_graph=False,workspace_type='short',
                    oge_task_numbers=[16],practice_revision=revision,geometry_number=16,geometry_branch=branch,
                    geometry_family=f'focused:{sid}:{form}',geometry_plan=plan)


def focused_variant(sid,level,i,v):
    polar,angle,diagram,measure=v.polar,v.angle,v.diagram,v.measure
    form=i%2;n=i//2+level
    if sid=='10.4.2.radii':
        a=24+4*n;b=180-2*a
        p={'O':[0,0],'A':polar(-b/2),'B':polar(b/2)}
        if not form:
            text=f'O — центр окружности, AB — хорда. Угол AOB равен {b}°. Найди сумму углов OAB и ABO.'
            value=2*a;marks=[angle('O','A','B',b)]
        else:
            text=f'O — центр окружности. Проведена хорда AB. Угол ABO равен {a}°. Найди угол OAB.'
            value=a;marks=[angle('B','A','O',a)]
        return text,value,diagram(p,[['A','B'],['A','O'],['B','O']],angles=marks),['OA и OB — равные радиусы.','Углы при основании равнобедренного треугольника равны; их сумма дополняет угол при вершине до 180°.'],form
    if sid=='10.4.1.chord_central':
        r=n+4
        p={'O':[0,0],'A':polar(0,r),'B':polar(60,r)}
        if not form:
            text=f'Хорда AB равна {r}. Центральный угол AOB равен 60°. Найди радиус окружности.'
            marks=[measure('A','B',r)]
        else:
            text=f'Угол AOB равен 60°, радиус окружности равен {r}. Найди длину хорды AB.'
            marks=[measure('O','A',r)]
        return text,r,diagram(p,[['A','B'],['O','A'],['O','B']],r,angles=[angle('O','A','B',60)],measures=marks),['OA и OB равны как радиусы.','Если угол при вершине равнобедренного треугольника равен 60°, все его углы равны и все стороны равны.'],form
    # At A=(8,0), AT points up. The angle between AT and chord AB is half arc AB.
    a=22+4*n
    p={'A':polar(0),'B':polar(2*a),'C':polar(215),'T':[8,8]}
    lines=[['A','T'],['A','B'],['A','C'],['B','C']]
    if not form:
        text=f'AT — касательная к окружности в точке A. Угол TAB равен {a}°, точка C лежит на большей дуге AB. Найди угол ACB.'
        marks=[angle('A','T','B',a)]
    else:
        text=f'AT — касательная в точке A, луч AT лежит по другую сторону от прямой AB, чем точка C окружности. Угол ACB равен {a}°. Найди угол TAB.'
        marks=[angle('C','A','B',a)]
    return text,a,diagram(p,lines,angles=marks),['Угол между касательной и хордой равен вписанному углу, опирающемуся на ту же дугу.','Сопоставь концы хорды с концами дуги, на которую опирается вписанный угол.'],form
