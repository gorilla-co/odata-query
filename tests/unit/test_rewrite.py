import pytest

from odata_query import ast
from odata_query.rewrite import AliasRewriter


def test_identifier_rewrite():
    rewriter = AliasRewriter({"a": "author"})
    _ast = ast.Compare(ast.Eq(), ast.Identifier("a"), ast.String("Bobby"))
    exp = ast.Compare(ast.Eq(), ast.Identifier("author"), ast.String("Bobby"))

    res = rewriter.visit(_ast)
    assert res == exp


def test_identifier_to_attribute_rewrite():
    rewriter = AliasRewriter({"a": "author/name"})
    _ast = ast.Compare(ast.Eq(), ast.Identifier("a"), ast.String("Bobby"))
    exp = ast.Compare(
        ast.Eq(), ast.Attribute(ast.Identifier("author"), "name"), ast.String("Bobby")
    )

    res = rewriter.visit(_ast)
    assert res == exp


def test_attribute_to_identifier_rewrite():
    rewriter = AliasRewriter({"author/name": "author_name"})
    _ast = ast.Compare(
        ast.Eq(), ast.Attribute(ast.Identifier("author"), "name"), ast.String("Bobby")
    )
    exp = ast.Compare(ast.Eq(), ast.Identifier("author_name"), ast.String("Bobby"))

    res = rewriter.visit(_ast)
    assert res == exp


def test_attribute_to_attribute_rewrite():
    rewriter = AliasRewriter({"author/name": "author/info/name"})
    _ast = ast.Compare(
        ast.Eq(), ast.Attribute(ast.Identifier("author"), "name"), ast.String("Bobby")
    )
    exp = ast.Compare(
        ast.Eq(),
        ast.Attribute(ast.Attribute(ast.Identifier("author"), "info"), "name"),
        ast.String("Bobby"),
    )

    res = rewriter.visit(_ast)
    assert res == exp


def test_identifier_to_function_rewrite():
    rewriter = AliasRewriter({"author_length": "length(author)"})
    _ast = ast.Compare(ast.Eq(), ast.Identifier("author_length"), ast.Integer(10))
    exp = ast.Compare(
        ast.Eq(),
        ast.Call(ast.Identifier("length"), [ast.Identifier("author")]),
        ast.Integer(10),
    )

    res = rewriter.visit(_ast)
    assert res == exp


def test_rewrite_attribute_owner():
    rewriter = AliasRewriter({"a": "author"})
    _ast = ast.Compare(
        ast.Eq(), ast.Attribute(ast.Identifier("a"), "name"), ast.String("Bobby")
    )
    exp = ast.Compare(
        ast.Eq(), ast.Attribute(ast.Identifier("author"), "name"), ast.String("Bobby")
    )

    res = rewriter.visit(_ast)
    assert res == exp


@pytest.mark.parametrize(
    "query, expected",
    [
        (
            "related/properties/any(p:p/id eq 1)",
            "related/properties/any(p:p/real_id eq 1)",
        ),
        (
            "related/properties/all(item:item/id ne 2)",
            "related/properties/all(item:item/real_id ne 2)",
        ),
        (
            "related/other/any(p:p/id eq 1) and p eq 2",
            "related/other/any(p:p/id eq 1) and price eq 2",
        ),
        (
            "props/any(p:p/id eq 1 and p/size gt 3)",
            "related/properties/any(p:p/real_id eq 1 and length(p/name) gt 3)",
        ),
        ("props/any()", "related/properties/any()"),
    ],
)
def test_rewrite_collection_aliases(lexer, parser, query, expected):
    rewriter = AliasRewriter(
        {
            "related/properties/id": "related/properties/real_id",
            "props": "related/properties",
            "props/size": "length(related/properties/name)",
            "p": "price",
        }
    )

    result = rewriter.visit(parser.parse(lexer.tokenize(query)))

    assert result == parser.parse(lexer.tokenize(expected))


@pytest.mark.parametrize(
    "query, expected",
    [
        (
            "orders/any(o:o/items/all(i:i/id eq o/id))",
            "orders/any(o:o/items/all(i:i/sku eq o/key))",
        ),
        (
            "orders/all(o:o/items/any(o:o/id eq 1) and o/id eq 2)",
            "orders/all(o:o/items/any(o:o/sku eq 1) and o/key eq 2)",
        ),
    ],
)
def test_rewrite_nested_collection_aliases(lexer, parser, query, expected):
    rewriter = AliasRewriter(
        {"orders/id": "orders/key", "orders/items/id": "orders/items/sku"}
    )

    result = rewriter.visit(parser.parse(lexer.tokenize(query)))

    assert result == parser.parse(lexer.tokenize(expected))


def test_rewrite_lambda_relative_alias(lexer, parser):
    rewriter = AliasRewriter({"p/id": "p/real_id"})
    query = parser.parse(lexer.tokenize("items/any(p:p/id eq 1)"))

    result = rewriter.visit(query)

    assert result == parser.parse(lexer.tokenize("items/any(p:p/real_id eq 1)"))


def test_shadowed_parameter_keeps_only_explicit_relative_aliases(lexer, parser):
    rewriter = AliasRewriter({"orders/id": "orders/key", "p/id": "p/real_id"})
    query = "orders/any(p:p/items/any(p:p/id eq 1) and p/id eq 2)"
    expected = "orders/any(p:p/items/any(p:p/real_id eq 1) and p/key eq 2)"

    result = rewriter.visit(parser.parse(lexer.tokenize(query)))

    assert result == parser.parse(lexer.tokenize(expected))


def test_collection_lambda_visits_subclass_hooks(lexer, parser):
    class TrackingRewriter(AliasRewriter):
        lambda_visits = 0
        parameter_visits = 0

        def visit_Any(self, node):
            return ast.All()

        def visit_Lambda(self, node):
            self.lambda_visits += 1
            return self.generic_visit(node)

        def visit_Identifier(self, node):
            if node is query.lambda_.identifier:
                self.parameter_visits += 1
            return super().visit_Identifier(node)

    query = parser.parse(lexer.tokenize("items/any(p:p/id eq 1)"))
    rewriter = TrackingRewriter({"items/id": "items/real_id"})

    result = rewriter.visit(query)

    assert rewriter.lambda_visits == 1
    assert rewriter.parameter_visits == 1
    assert result == parser.parse(lexer.tokenize("items/all(p:p/real_id eq 1)"))
