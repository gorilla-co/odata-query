from copy import copy
from typing import Dict, Optional

from . import ast
from .grammar import ODataLexer, ODataParser
from .visitor import NodeTransformer


def _is_descendant(path: ast._Node, owner: ast._Node) -> bool:
    while isinstance(path, ast.Attribute):
        path = path.owner
        if path == owner:
            return True
    return False


class _LambdaPaths(NodeTransformer):
    """Make paths in an alias or its replacement relative to a lambda."""

    def __init__(self, owners: tuple[ast._Node, ...], param: ast.Identifier):
        self.owners = owners
        self.param = param

    def visit(self, node: ast._Node) -> ast._Node:
        if node in self.owners:
            return self.param
        return super().visit(node)

    def visit_Call(self, node: ast.Call) -> ast.Call:
        return ast.Call(node.func, [self.visit(arg) for arg in node.args])


class AliasRewriter(NodeTransformer):
    """
    A :class:`NodeTransformer` that replaces aliases in the :term:`AST` with their
    aliased identifiers or attributes.

    Args:
        field_aliases: A mapping of aliases to their full name. These can
            be identifiers, attributes, and even function calls in odata
            syntax.
        lexer: Optional lexer instance to use. If not passed, will construct
            the default one.
        parser: Optional parser instance to use. If not passed, will construct
            the default one.
    """

    def __init__(
        self,
        field_aliases: Dict[str, str],
        lexer: Optional[ODataLexer] = None,
        parser: Optional[ODataParser] = None,
    ):
        self.field_aliases = field_aliases

        if not lexer:
            lexer = ODataLexer()
        if not parser:
            parser = ODataParser()

        self.replacements = {
            parser.parse(lexer.tokenize(k)): parser.parse(lexer.tokenize(v))
            for k, v in self.field_aliases.items()
        }

    def visit_Identifier(self, node: ast.Identifier) -> ast._Node:
        """:meta private:"""
        if node in self.replacements:
            return self.replacements[node]
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast._Node:
        """:meta private:"""
        if node in self.replacements:
            return self.replacements[node]
        else:
            new_owner = self.visit(node.owner)
            return ast.Attribute(new_owner, node.attr)

    def visit_CollectionLambda(
        self, node: ast.CollectionLambda
    ) -> ast.CollectionLambda:
        """:meta private:"""
        owner = self.visit(node.owner)
        if node.lambda_ is None:
            return ast.CollectionLambda(owner, node.operator, None)

        # Bind collection paths to the parameter only inside this predicate.
        # A nested lambda may shadow a parameter or refer to an outer one.
        param = node.lambda_.identifier
        scoped = copy(self)
        scoped.replacements = {
            key: value
            for key, value in self.replacements.items()
            if key != param and not _is_descendant(key, param)
        }
        # Rules for the original collection take precedence over rules for
        # its expanded path, regardless of the order of the aliases.
        prefixes = (owner,) if owner == node.owner else (owner, node.owner)
        relative = _LambdaPaths(prefixes, param)
        for prefix in prefixes:
            for key, value in self.replacements.items():
                if key not in prefixes and _is_descendant(key, prefix):
                    scoped.replacements[relative.visit(key)] = relative.visit(value)

        expression = scoped.visit(node.lambda_.expression)
        return ast.CollectionLambda(owner, node.operator, ast.Lambda(param, expression))


class IdentifierStripper(NodeTransformer):
    """
    A :class:`NodeTransformer` that strips the given identifier off of
    attributes. E.g. ``author/name`` -> ``name``.

    Args:
        strip: The identifier to strip off of all attributes in the :term:`AST`
    """

    def __init__(self, strip: ast.Identifier):
        self.strip = strip

    def visit_Attribute(self, node: ast.Attribute) -> ast._Node:
        """:meta private:"""
        if node.owner == self.strip:
            return ast.Identifier(node.attr)
        elif isinstance(node.owner, ast.Attribute):
            return ast.Attribute(self.visit(node.owner), node.attr)

        return node
