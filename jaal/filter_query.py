"""
Evaluate the text of the filter boxes against a dataframe.

The text comes from the browser, so it is never passed to `DataFrame.query()` or
`eval()`, which can run arbitrary code. It is only parsed into a syntax tree, and the
few node types which are allowed are evaluated here. Anything else is an error.
"""
# import
import ast
import operator
import re
import pandas as pd

COMPARISONS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}

# strings and comments come first, so that the special characters inside them are left alone
TOKENS = re.compile(r"""
    '(?:\\.|[^'\\\n])*' | "(?:\\.|[^"\\\n])*" | \#[^\n]*
    | `(?P<column>[^`\n]+)`
    | (?P<boolean>[&|])
""", re.VERBOSE)


class FilterError(ValueError):
    """The filter text is not supported"""


def filter_dataframe(df, text):
    """Return the rows of the dataframe which match the filter text

    Supports a subset of the pandas query syntax: column names (in backticks if they are
    not valid Python names), `index`, constants, lists of constants, comparisons, in / not in,
    and / or / not, & / | / ~ and brackets.

    Parameters
    -------------
    df: pandas dataframe
        the data to filter

    text: string
        the filter text
    """
    tree, backticked = _parse(text)
    mask = _Evaluator(df, backticked).mask(tree)
    # missing values (nullable dtypes) do not match
    return df[mask.fillna(False).astype(bool)]


def _parse(text):
    """Parse the text; returns the syntax tree and the columns the backtick placeholders stand for
    """
    backticked = {}

    def replace(match):
        if match.group('column'):
            placeholder = f"_jaal_backtick_{len(backticked)}"
            backticked[placeholder] = match.group('column')
            return f" {placeholder} "
        if match.group('boolean'):
            # like pandas, give & and | the precedence of and / or
            return " and " if match.group('boolean') == "&" else " or "
        return match.group()

    # the brackets allow the text to span multiple lines
    source = "(" + TOKENS.sub(replace, text) + "\n)"
    return ast.parse(source, mode='eval').body, backticked


class _Evaluator:
    def __init__(self, df, backticked):
        self.df = df
        self.backticked = backticked

    def mask(self, node):
        """Evaluate a condition to a boolean series"""
        if isinstance(node, ast.BoolOp):
            combine = operator.and_ if isinstance(node.op, ast.And) else operator.or_
            result = self.mask(node.values[0])
            for value in node.values[1:]:
                result = combine(result, self.mask(value))
            return result
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.Not, ast.Invert)):
            return ~self.mask(node.operand)
        if isinstance(node, ast.Compare):
            # a < b < c means (a < b) and (b < c)
            operands = [self.operand(x) for x in [node.left] + node.comparators]
            result = self.compare(node.ops[0], operands[0], operands[1])
            for op, left, right in zip(node.ops[1:], operands[1:], operands[2:]):
                result = result & self.compare(op, left, right)
            return result
        if isinstance(node, ast.Name):
            column = self.column(node.id)
            if pd.api.types.is_bool_dtype(column):
                return column
            raise FilterError("a column used as a condition should be boolean")
        raise FilterError(f"{type(node).__name__} is not supported")

    def operand(self, node):
        """Evaluate one side of a comparison to a column, a constant or a list of constants"""
        if isinstance(node, ast.Name):
            return self.column(node.id)
        try:
            # only builds literals, never runs code
            value = ast.literal_eval(node)
        except ValueError:
            raise FilterError(f"{type(node).__name__} is not supported") from None
        items = value if isinstance(value, (list, tuple)) else [value]
        if not all(x is None or isinstance(x, (str, int, float)) for x in items):
            raise FilterError("only text, numbers, True, False and None are supported")
        return list(value) if isinstance(value, tuple) else value

    def column(self, name):
        name = self.backticked.get(name, name)
        if name in self.df.columns:
            return self.df[name]
        if name == 'index':
            return self.df.index.to_series()
        raise FilterError(f"unknown column: {name}")

    def compare(self, op, left, right):
        if not isinstance(left, pd.Series) and not isinstance(right, pd.Series):
            raise FilterError("a comparison needs at least one column")
        is_membership = isinstance(op, (ast.In, ast.NotIn))
        # like pandas, == and != with a list mean in and not in
        if is_membership or (isinstance(op, (ast.Eq, ast.NotEq))
                             and (isinstance(left, list) or isinstance(right, list))):
            # like pandas, `[1, 2] in column` is the same as `column in [1, 2]`
            if not isinstance(left, pd.Series):
                left, right = right, left
            if not isinstance(right, (list, pd.Series)):
                right = [right]
            result = left.isin(right)
            return ~result if isinstance(op, (ast.NotIn, ast.NotEq)) else result
        if type(op) not in COMPARISONS or isinstance(left, list) or isinstance(right, list):
            raise FilterError("this comparison is not supported")
        return COMPARISONS[type(op)](left, right)
