import pandas as pd
import pytest
from jaal import Jaal
from jaal.filter_query import filter_dataframe


@pytest.fixture
def jaal():
    edge_df = pd.DataFrame({
        'from': ['a', 'b', 'c'], 'to': ['b', 'c', 'a'],
        'weight': [1, 5, 10], 'edge type': ['x', 'y', 'x']})
    node_df = pd.DataFrame({
        'id': ['a', 'b', 'c'], 'age': [10, 20, 30],
        'full name': ['Ann & Al', 'Bob', "it's | C"], 'alive': [True, False, True]})
    return Jaal(edge_df, node_df)


def node_ids(jaal, text):
    return [x['id'] for x in jaal._callback_filter_nodes({}, text)['nodes']]


def edge_ids(jaal, text):
    return [x['id'] for x in jaal._callback_filter_edges({}, text)['edges']]


@pytest.mark.parametrize("text, expected", [
    ('age > 10', 'bc'),
    ('10 < age <= 20', 'b'),
    ('age > -1.5 and id != "a"', 'bc'),
    ('age == 10 | age == 30', 'ac'),
    ('age > 10 & age < 30', 'b'),
    ('~(age > 10)', 'a'),
    ('not age > 10', 'a'),
    ('id in ["a", "c"]', 'ac'),
    ('id not in ("a", "c")', 'b'),
    ('["a", "c"] in id', 'ac'),
    ('id == ["a", "c"]', 'ac'),
    ('id != ["a", "c"]', 'b'),
    ('id in "a"', 'a'),
    ('alive', 'ac'),
    ('~alive', 'b'),
    ('alive == True and age > 10', 'c'),
    ('`full name` == "Ann & Al"', 'a'),
    ('`full name` == "it\'s | C"', 'c'),
    ('id == label', 'abc'),
    ('index >= 1', 'bc'),
    ('age > 10  # a comment, isn\'t it', 'bc'),
    ('age > 100', ''),
])
def test_node_filter(jaal, text, expected):
    assert node_ids(jaal, text) == list(expected)
    # same rows as pandas
    df = pd.DataFrame(jaal.data['nodes'])
    assert df.query(text)['id'].tolist() == list(expected)


def test_filter_can_span_lines(jaal):
    assert node_ids(jaal, 'age > 10\nand age < 30\n') == ['b']


@pytest.mark.parametrize("text, expected", [
    ('weight >= 5', ['b__c', 'c__a']),
    ('`from` == "a"', ['a__b']),
    ('`edge type` in ["x"] and weight > 1', ['c__a']),
])
def test_edge_filter(jaal, text, expected):
    assert edge_ids(jaal, text) == expected


def test_missing_values_do_not_match():
    df = pd.DataFrame({'n': pd.array([1, None, 3], dtype='Int64')})
    assert filter_dataframe(df, 'n > 1').index.tolist() == [2]
    assert filter_dataframe(df, 'not n > 1').index.tolist() == [0]


@pytest.mark.parametrize("payload", [
    "@pd.io.common.os.system('echo x > {marker}')",
    "age > 0 and @pd.io.common.os.system('echo x > {marker}') == 0",
    "age == @pd.io.common.os.system('echo x > {marker}')",
    "age in [@pd.io.common.os.system('echo x > {marker}')]",
    "`age` > 0 | @pd.io.common.os.system('echo x > {marker}')",
    "__import__('os').system('echo x > {marker}') == 0",
    "age > 0 and open('{marker}', 'w')",
    "id.to_csv('{marker}')",
])
def test_code_is_rejected_and_not_run(jaal, tmp_path, capsys, payload):
    marker = tmp_path / 'marker'
    text = payload.format(marker=marker.as_posix())
    # rejected filters show the whole graph
    assert node_ids(jaal, text) == ['a', 'b', 'c']
    assert 'wrong node filter query!!' in capsys.readouterr().out
    assert len(edge_ids(jaal, text.replace('age', 'weight').replace('id.', 'label.'))) == 3
    assert 'wrong edge filter query!!' in capsys.readouterr().out
    assert not marker.exists()


@pytest.mark.parametrize("text", [
    '', ' ', 'age', 'age >', '1 == 1', 'unknown > 1', 'age > @limit', 'id.str.contains("a")',
    'id.str', 'age.max() == 30', 'abs(age) > 1', 'age + 1 > 5', '-age < 0', 'age[0] == 1',
    'age is None', 'age == [[1]]', 'age == {1: 2}', 'age == {1}', 'age == 1j', 'age == b"a"',
    'id == f"{age}"', 'age > [1, 2]', 'age = 1', '(age := 1) > 0', 'lambda: 1',
    '[x for x in age]', 'alive if alive else alive', 'age > 1, age < 5', 'age > 1; age < 5',
])
def test_unsupported_syntax_is_rejected(jaal, text):
    with pytest.raises((ValueError, SyntaxError)):
        filter_dataframe(pd.DataFrame(jaal.data['nodes']), text)


def test_cleared_filter_shows_everything(jaal):
    assert node_ids(jaal, None) == ['a', 'b', 'c']
