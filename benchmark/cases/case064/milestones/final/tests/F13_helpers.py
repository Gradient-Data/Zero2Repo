# feature: F13
"""Public attributed delta readers and semantic edit application."""
from copy import deepcopy
from F04_helpers import rich_positions
from F05_helpers import assert_semantic_equal

VERSION_JS = r'''
import * as delta from 'lib0/delta';
function make_versions() {
  const base = new Y.Doc({gc:false});
  const root = base.get('tree');
  root.setAttr('color','red'); root.setAttr('stable',7);
  root.insert(0,'abcd');
  const child = new Y.Node('Leaf'); root.insert(4,[child]); child.insert(0,'seed');
  base.get('untouched').insert(0,'safe');
  const later = Y.cloneDoc(base); const n = later.get('tree');
  n.format(0,1,{bold:true}); n.delete(1,1); n.insert(1,'X');
  n.setAttr('color','blue'); n.get(4).delete(0,1); n.get(4).insert(0,'S');
  n.insert(2,'temporary'); n.delete(2,9);
  return {base,later,n};
}
'''


def decode_attributions(value):
    if value is None:
        return {}
    assert isinstance(value, dict), value
    result = {}
    for key, values in value.items():
        if key == 'format':
            result[key] = {k: sorted(v) if v is not None else None for k,v in values.items()}
        else:
            assert isinstance(values, list), value
            result[key] = sorted(values)
    return result


def attributed_state(raw):
    assert raw['type'] == 'delta'
    attrs = {}
    for key, op in raw.get('attrs', {}).items():
        assert op['type'] == 'insert', op
        v = op['value']
        attrs[key] = (attributed_state(v) if isinstance(v,dict) and v.get('type') == 'delta' else v,
                      decode_attributions(op.get('attribution')))
    positions = []
    for op in raw.get('children', []):
        assert op.get('type') == 'insert', op
        a = decode_attributions(op.get('attribution'))
        if isinstance(op['insert'], str):
            positions += [(*p,a) for p in rich_positions({'children':[op]})]
        else:
            for v in op['insert']:
                positions.append(('node' if isinstance(v,dict) and v.get('type') == 'delta' else 'embed',
                    attributed_state(v) if isinstance(v,dict) and v.get('type') == 'delta' else v,
                    op.get('format',{}),a))
    return {'name':raw.get('name'), 'attrs':attrs, 'positions':positions}


def attributed_text(text, formatting=None, attribution=None):
    return [(*p,decode_attributions(attribution)) for p in rich_positions(
        {'children':[{'type':'insert','insert':text,'format':formatting or {}}]})]


def _patch(target, patch):
    """Formatting patches replace whole property values; null removes a key."""
    result = deepcopy(target)
    if patch is None:
        return result
    assert isinstance(patch, dict), patch
    for key, value in patch.items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = deepcopy(value)
    return result


def _attribution_patch(target, op):
    if 'attribution' not in op:
        return deepcopy(target)
    patch = op['attribution']
    if patch is None:
        return {}
    assert isinstance(patch, dict), patch
    result = deepcopy(target)
    for key, value in patch.items():
        if value is None:
            result.pop(key, None)
        elif key == 'format':
            props = _patch(result.get('format', {}), value)
            if props:
                result['format'] = props
            else:
                result.pop('format', None)
        else:
            assert key in ('insert', 'delete') and isinstance(value, list), patch
            result[key] = deepcopy(value)
    return result


def _edit_length(value, available):
    assert type(value) in (int, float) and value == int(value), value
    assert 0 <= value <= available, (value, available)
    return int(value)


def apply_attributed_edit(state, edit):
    """Interpret public root/nested edits independently, without product compose/apply."""
    assert isinstance(edit, dict) and edit.get('type') == 'delta', edit
    result = deepcopy(state)
    for key, op in edit.get('attrs',{}).items():
        if op['type'] == 'delete':
            result['attrs'].pop(key,None)
        elif op['type'] == 'modify':
            old, attr = result['attrs'][key]
            result['attrs'][key] = (apply_attributed_edit(old,op['value']),
                                   _attribution_patch(attr,op))
        else:
            assert op['type'] == 'insert',op
            v=op['value']
            result['attrs'][key]=(attributed_state(v) if isinstance(v,dict) and v.get('type')=='delta' else v,
                                  decode_attributions(op.get('attribution')))
    cursor=0
    for op in edit.get('children',[]):
        if 'delete' in op:
            count = _edit_length(op['delete'], len(result['positions'])-cursor)
            del result['positions'][cursor:cursor+count]
        elif op.get('type') == 'insert':
            added=attributed_state({'type':'delta','children':[op]})['positions']
            result['positions'][cursor:cursor]=added; cursor+=len(added)
        elif op.get('type') == 'retain':
            count = _edit_length(op['retain'], len(result['positions'])-cursor)
            for i in range(cursor,cursor+count):
                k,v,f,a=result['positions'][i]
                result['positions'][i]=(k,v,_patch(f,op.get('format')),_attribution_patch(a,op))
            cursor+=count
        else:
            assert op['type']=='modify',op
            assert 0 <= cursor < len(result['positions']), op
            k,v,f,a=result['positions'][cursor]
            assert k == 'node', (k, op)
            result['positions'][cursor]=(k,apply_attributed_edit(v,op['value']),
                _patch(f,op.get('format')),_attribution_patch(a,op))
            cursor+=1
    return result

def settle_replaced_attrs(state, keys):
    """FP-13.03 requires a changed attribute to be distinguishable from an unchanged one; it does not fix whether a
    replaced value shows as an insertion alone or as an insertion that also removes the earlier value. For the named
    replaced attributes, an attribution of insert plus delete carrying the same values reads as insert."""
    state = deepcopy(state)
    for key in keys:
        if key in state['attrs']:
            value, attribution = state['attrs'][key]
            if set(attribution) == {'insert', 'delete'} and attribution['insert'] == attribution['delete']:
                state['attrs'][key] = (value, {'insert': attribution['insert']})
    return state


def _version_view():
    leaf={'name':'Leaf','attrs':{},'positions':
        attributed_text('s',attribution={'delete':[]})+attributed_text('S',attribution={'insert':[]})+attributed_text('eed')}
    return {'name':None,'attrs':{'color':('blue',{'insert':[]}), 'stable':(7,{})},'positions':
        attributed_text('a',{'bold':True},{'format':{'bold':[]}})+
        attributed_text('b',attribution={'delete':[]})+attributed_text('X',attribution={'insert':[]})+
        attributed_text('cd')+[('node',leaf,{}, {})]}

