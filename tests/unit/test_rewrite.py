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
