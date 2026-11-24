"""Test module of the references."""
import unittest
from books import Books

import os
import re
import sys


def slugify(txt):
    """Slugify function."""
    output = txt.lower()
    output = re.sub(r'\]\([^)]*\)', ']', output)  # remove the content of parenthesis if reference
    output = re.sub(r'<[^>]+>', '', output)
    output = output.replace('+', 'p')
    output = re.sub(r"[\(\):`'=]", '', output)
    output = re.sub(r'\\_', '_', output)
    output = re.sub(r'[\W-]+', '-', output)
    output = re.sub(r'^-*', '', output)
    output = re.sub(r'-*$', '', output)
    return output.strip(' ').strip('-')


def without_fenced_code(content):
    """Remove closed Showdown fences before checking links in the remaining text."""
    if '```' not in content:
        return content
    lines = content.split('\n')
    quote = re.compile(r'^ {0,3}>[ \t]?')
    item = re.compile(r'^( {0,3})(?:[*+-]|[0-9]+\.)[ \t]+')

    def scan(block, start):
        # Showdown handles column-zero fences before processing containers.
        delimiters = [i for i, line in enumerate(block) if line.startswith('```')]
        delimiters = iter(delimiters)
        for opening in delimiters:
            closing = next(delimiters, None)
            # Showdown requires a newline on both sides of the fence body.
            if closing == opening + 1:
                closing = next(delimiters, None)
            if closing is None:
                break
            # The closing delimiter consumes three backticks; following prose survives.
            lines[start + opening:start + closing] = [''] * (closing - opening)
            lines[start + closing] = ' ' + block[closing][3:]
            block[opening:closing + 1] = [''] * (closing - opening + 1)

        i = 0
        while i < len(block):
            first = block[i]
            end = i + 1
            if quote.match(first):
                nested = [quote.sub('', first, count=1)]
                while end < len(block) and (quote.match(block[end]) or block[end].strip()):
                    nested.append(quote.sub('', block[end], count=1))
                    end += 1
            else:
                marker = item.match(first)
                if not marker:
                    i += 1
                    continue
                nested = [first[marker.end():]]
                while end < len(block):
                    line = block[end]
                    sibling = item.match(line)
                    if sibling and len(sibling.group(1)) <= len(marker.group(1)):
                        break
                    if line and not line.startswith((' ', '\t')) and not block[end - 1].strip():
                        break
                    nested.append(re.sub(r'^(?: {1,4}|\t)', '', line, count=1))
                    end += 1
            if any('```' in line for line in nested):
                scan(nested, start + i)
            i = end

    scan(lines[:], 0)
    return '\n'.join(lines)


class TestFencedExamples(unittest.TestCase):
    """Check fence handling independently of the documentation corpus."""

    def test_closed_examples(self):
        link = '[camera](missing-camera.md)'
        for example in ('> ```md\n> %s\n> ```',
                        '- outer\n    - inner\n\n        ```md\n        %s\n        ```'):
            self.assertNotIn(link, without_fenced_code(example % link))
            self.assertIn(link, without_fenced_code((example % link) + '\n' + link))

    def test_unclosed_examples(self):
        link = '[camera](missing-camera.md)'
        for example in ('```md\n%s', '> ```md\n\n%s', '> ```md\n\n%s\n\n> ```'):
            self.assertIn(link, without_fenced_code(example % link))


class TestReferences(unittest.TestCase):
    """Unit test of the references."""

    def setUp(self):
        """Setup."""
        books = Books()
        self.anchors = {}
        for book in books.books:

            # we are not responsible of the content of the discord chats
            if book.name == 'discord':
                continue

            for md_path in book.md_paths:
                anchors = []
                args = {} if sys.version_info[0] < 3 else {'encoding': 'utf-8'}
                with open(md_path, **args) as f:
                    skipUntil = ''
                    for line in f:
                        if skipUntil:
                            if skipUntil in line:
                                skipUntil = ''
                            continue
                        if '<a' in line and 'name=' in line:
                            for m in re.finditer(
                                    r'<a[^>]*name\s*=\s*"(.*)"[^>]*>',
                                    line.strip()):
                                anchors.append(m.group(1))
                        if re.match(r'```', line):
                            skipUntil = '```'
                            continue
                        elif line.startswith('#'):
                            m = re.match(r'^#{1,4} .*$', line)
                            if m:
                                title = re.sub(r'^#*', '', line)
                                anchors.append(slugify(title))
                        elif line.startswith('%figure'):
                            title = slugify(line.replace('%figure', ''))
                            if title:
                                anchors.append(slugify(title))
                        elif line.startswith('%api'):
                            title = line.replace('%api', '')
                            anchors.append(slugify(title))
                        elif "**wb" in line:
                            for m in re.finditer(r'\*\*(wb[^\*]*)\*\*', line):
                                anchor = m.group(1).replace('\\_', '_')
                                anchors.append(anchor)
                self.anchors[md_path] = anchors

    def test_anchors_are_unique(self):
        """Test that the anchors are unique."""
        books = Books()
        for book in books.books:

            # we are not responsible of the content of the discord chats
            if book.name == 'discord':
                continue

            for md_path in book.md_paths:
                anchors = self.anchors[md_path]
                s = set()
                for a in anchors:
                    if a in s:
                        self.assertTrue(
                            False,
                            msg='%s: Anchors "%s" are not unique'
                                % (md_path, a)
                        )
                    s.add(a)

    def test_references_are_valid(self):
        """Test that the MD files refer valid URLs."""
        books = Books()
        for book in books.books:

            # we are not responsible of the content of the discord chats
            if book.name == 'discord':
                continue

            for md_path in book.md_paths:
                args = {} if sys.version_info[0] < 3 else {'encoding': 'utf-8'}
                with open(md_path, **args) as f:
                    content = without_fenced_code(f.read())
                for m in re.finditer(r"[^!]\[(.*?)\]\(([^\)]+)\)", content):
                    # remove parameters
                    ref = m.group(2)
                    # 1. external link
                    self.assertFalse(
                        ref.startswith('www'),
                        msg='URL should not start with "www": "%s"' % (ref)
                    )
                    if ref.startswith('http'):
                        continue
                    # 3. steam link
                    if ref.startswith('steam:'):
                        continue
                    # 4. mailto
                    if ref.startswith('mailto:'):
                        mailto = ref[len('mailto:'):]
                        m = re.match(r'^([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)$', mailto)
                        self.assertIsNotNone(
                            m,
                            msg='Invalid address "%s"' % (mailto)
                        )
                        continue
                    # 5. variable (the variable should be in format `url.something`)
                    if ref.startswith('{{'):
                        if re.match(r'{{\s{0,}url\..*}}', ref) is not None:
                            continue
                    # 6. link to another MD file
                    link = ''
                    anchor = ''
                    if ref.startswith('#'):
                        anchor = ref[1:]  # Remove the '#' character.
                    else:
                        ref = ref.split('#')
                        link = ref[0]
                        if len(ref) > 1:
                            anchor = ref[1]
                    if link != '':
                        self.assertTrue(
                            link.endswith('.md'),
                            msg='Invalid reference "%s" in %s:\n-> "%s"' %
                                (ref, md_path, m.group(0))
                        )
                        file_path = os.path.join(book.path, link)
                        self.assertTrue(
                            os.path.isfile(file_path),
                            msg='%s: "%s" not found' % (md_path, file_path)
                        )
                    # 7. Anchor
                    if anchor != '':
                        file_path = ''
                        if link == '':
                            file_path = os.path.join(book.path, md_path)
                        else:
                            file_path = os.path.join(book.path, link)
                        file_path = os.path.abspath(file_path)  # Remove '..'-like patterns from file_path.
                        found = anchor in self.anchors[file_path]
                        self.assertTrue(
                            found, msg='%s: %s#%s not found' %
                            (md_path, file_path, anchor)
                        )
