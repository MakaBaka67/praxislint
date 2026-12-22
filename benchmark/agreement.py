"""Agreement on the same observations before reconciling independent grades."""
from assessment import array, fields, require, strings, text


def _index(rows, expected, names):
    result = {}
    for row in array(rows):
        fields(row, 'id verdict quality')
        key = text(row['id'])
        require(key == row['id'] and key in expected and key not in result,
                'Unknown or duplicate observation')
        verdict = row['verdict']
        require(verdict in ('supported', 'uncertain', 'rejected'), 'Expected a factual verdict')
        quality = row['quality']
        require(isinstance(quality, dict) and quality.keys() == names
                and all(type(v) is bool for v in quality.values()), 'Incomplete or invalid grade')
        result[key] = {'verdict': verdict, **quality}
    require(result.keys() == expected, 'Missing independent grades')
    return result


def compare(sample, criteria, primary, secondary):
    """Use the frozen IDs, not the intersection of returned sheets.

    A caller joining blinded packets must verify their mapping and content first.
    Agreement describes this sample only. It cannot establish correctness.
    """
    keys, names = strings(sample), strings(criteria)
    require(keys == sample and names == criteria and names and 'verdict' not in names,
            'Use canonical IDs and distinct quality criteria')
    left, right = (_index(sheet, set(keys), set(names)) for sheet in (primary, secondary))

    def column(name):
        a = {k for k in keys if left[k][name] == ('supported' if name == 'verdict' else True)}
        b = {k for k in keys if right[k][name] == ('supported' if name == 'verdict' else True)}
        different = [k for k in keys if left[k][name] != right[k][name]]
        return dict(_overlap(a, b, len(keys)), different=different, exact=len(keys)-len(different))

    columns = {name: column(name) for name in ['verdict', *names]}
    disputed = {k for col in columns.values() for k in col['different']}

    def complete(sheet):
        return {k for k, row in sheet.items() if row['verdict'] == 'supported'
                and all(row[name] for name in names)}

    return dict(paired=len(keys), exact=len(keys)-len(disputed), criteria=columns,
                complete=_overlap(complete(left), complete(right), len(keys)))


def _overlap(a, b, count):
    union = len(a | b)
    return dict(both=len(a & b), either=union, primaryOnly=len(a - b),
                secondaryOnly=len(b - a), neither=count - union,
                overlap=len(a & b)/union if union else None)
