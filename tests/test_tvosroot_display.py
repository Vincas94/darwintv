import os
import stat
from pathlib import Path

import pytest

from tools.tvosroot.tvosroot_display import (
    Tree,
    entry_of,
    expected,
    is_macho,
    main,
    remodes,
    walk,
)

MAGICS = ("cffaedfe", "feedfacf", "cefaedfe", "feedface", "cafebabe", "bebafeca")


def _mode(path: Path) -> int:
    return os.lstat(path).st_mode & 0o7777


def _sprout(root: Path) -> None:
    """The same empty skeleton under ``root``: what a root of tvOS has, in little."""
    for directory in ("private/var", "bin"):
        (root / directory).mkdir(parents=True)
    (root / "private/var/tmp").mkdir()
    (root / "private/var/run").mkdir()
    (root / "bin/ps").write_text("#!/bin/sh\n")
    (root / "lib.plist").write_text("{}\n")
    (root / "plain").write_text("plain\n")


def _reference(tmp_path: Path) -> Path:
    """The modes of the system volume: what a plain user may set, and the builder must keep."""
    reference = tmp_path / "reference"
    _sprout(reference)
    os.chmod(reference / "private/var/tmp", 0o1777)
    os.chmod(reference / "private/var/run", 0o0775)
    os.chmod(reference / "bin/ps", 0o4755)
    os.chmod(reference / "lib.plist", 0o0664)
    return reference


def _image(tmp_path: Path) -> Path:
    """What ditto leaves of the skeleton, run by a plain user: the special bits are gone, the
    write bits of the group and of the others stay."""
    image = tmp_path / "image"
    _sprout(image)
    os.chmod(image / "private/var/run", 0o0775)
    os.chmod(image / "lib.plist", 0o0664)
    os.chmod(image / "bin/ps", 0o755)
    return image


def test_walk_gives_the_root_first_and_a_directory_before_what_it_holds(tmp_path: Path) -> None:
    (tmp_path / "b").mkdir()
    (tmp_path / "a").mkdir()
    (tmp_path / "a/y").write_text("y")
    (tmp_path / "link").symlink_to("a")

    paths = [rel for rel, _ in walk(tmp_path)]

    assert paths[0] == ""
    assert set(paths[1:]) == {"a", "a/y", "b", "link"}
    assert paths.index("a") < paths.index("a/y")
    kinds = {rel: stat.S_IFMT(st.st_mode) for rel, st in walk(tmp_path)}
    assert kinds == {
        "": stat.S_IFDIR,
        "a": stat.S_IFDIR,
        "a/y": stat.S_IFREG,
        "b": stat.S_IFDIR,
        "link": stat.S_IFLNK,
    }


def test_entry_keeps_the_permission_bits_and_drops_the_type(tmp_path: Path) -> None:
    path = tmp_path / "ps"
    path.write_text("#!/bin/sh\n")
    os.chmod(path, 0o4755)

    entry = entry_of(os.lstat(path))

    assert entry.kind == stat.S_IFREG
    assert entry.mode == 0o4755
    assert entry.size == len("#!/bin/sh\n")


def test_tree_holds_an_entry_only_for_its_kind(tmp_path: Path) -> None:
    (tmp_path / "dir").mkdir()
    (tmp_path / "file").write_text("f")
    tree = Tree(tmp_path)

    assert set(tree.entries) == {"", "dir", "file"}
    assert tree.holds("dir", stat.S_IFDIR) is not None
    assert tree.holds("dir", stat.S_IFREG) is None
    assert tree.holds("nowhere", stat.S_IFDIR) is None


def test_expected_takes_the_first_tree_that_holds_the_entry(tmp_path: Path) -> None:
    (tmp_path / "one").mkdir()
    (tmp_path / "one/x").mkdir()
    (tmp_path / "two").mkdir()
    (tmp_path / "two/x").write_text("x")
    one, two = Tree(tmp_path / "one"), Tree(tmp_path / "two")

    assert expected([one, two], "x", stat.S_IFREG) == two.entries["x"]
    assert expected([one, two], "x", stat.S_IFDIR) == one.entries["x"]
    assert expected([one, two], "x", stat.S_IFLNK) is None


@pytest.mark.parametrize("magic", MAGICS)
def test_is_macho_knows_the_magics_of_both_byte_orders(tmp_path: Path, magic: str) -> None:
    thin = tmp_path / "thin"
    thin.write_bytes(bytes.fromhex(magic) + b"\0" * 60)

    assert is_macho(thin) is True


def test_is_macho_refuses_what_is_not_one(tmp_path: Path) -> None:
    zip_ = tmp_path / "archive"
    zip_.write_bytes(b"PK\x03\x04")
    empty = tmp_path / "empty"
    empty.write_bytes(b"")
    short = tmp_path / "short"
    short.write_bytes(b"\xce")

    assert is_macho(zip_) is False
    assert is_macho(empty) is False
    assert is_macho(short) is False


def test_remodes_gives_back_what_ditto_lost_and_keeps_the_rest(tmp_path: Path) -> None:
    reference, image = _reference(tmp_path), _image(tmp_path)

    counts = remodes(image, [Tree(reference)])

    assert _mode(image / "private/var/tmp") == 0o1777
    assert _mode(image / "private/var/run") == 0o0775
    assert _mode(image / "bin/ps") == 0o4755
    assert _mode(image / "lib.plist") == 0o0664
    assert _mode(image / "plain") == 0o644
    assert counts.changed == 2
    assert counts.kept == 7
    assert (counts.links, counts.other_kind, counts.without, counts.refused) == (0, 0, 0, [])


def test_remodes_takes_the_first_tree_that_holds_the_entry(tmp_path: Path) -> None:
    reference = _reference(tmp_path)
    os.remove(reference / "bin/ps")
    os.chmod(reference / "lib.plist", 0o0600)
    whole = _reference(tmp_path / "whole")
    image = _image(tmp_path)

    remodes(image, [Tree(reference), Tree(whole)])

    assert _mode(image / "lib.plist") == 0o0600
    assert _mode(image / "bin/ps") == 0o4755


def test_remodes_leaves_the_links_what_no_tree_holds_and_another_kind(tmp_path: Path) -> None:
    reference, image = _reference(tmp_path), _image(tmp_path)
    (reference / "kind").mkdir()
    (image / "kind").write_text("a file where the reference has a directory\n")
    (image / "kind").chmod(0o600)
    (image / "added").mkdir()
    (image / "link").symlink_to("plain")
    (reference / "link").symlink_to("plain")

    counts = remodes(image, [Tree(reference)])

    assert counts.links == 1
    assert counts.other_kind == 1
    assert counts.without == 1
    assert _mode(image / "kind") == 0o600
    assert os.readlink(image / "link") == "plain"
    assert _mode(image / "private/var/tmp") == 0o1777


def test_remodes_sets_a_directory_after_what_it_holds(tmp_path: Path) -> None:
    reference, image = tmp_path / "reference", tmp_path / "image"
    for base, dir_mode, file_mode in ((reference, 0o500, 0o644), (image, 0o700, 0o664)):
        (base / "locked").mkdir(parents=True)
        (base / "locked/f").write_text("f")
        os.chmod(base / "locked", dir_mode)
        os.chmod(base / "locked/f", file_mode)

    counts = remodes(image, [Tree(reference)])

    assert counts.changed == 2
    assert _mode(image / "locked/f") == 0o644
    assert _mode(image / "locked") == 0o500
    os.chmod(image / "locked", 0o700)


def test_remodes_goes_on_and_names_what_it_could_not_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reference, image = _reference(tmp_path), _image(tmp_path)
    chmod = os.chmod

    def refusing(path: Path, mode: int, **kwargs: int) -> None:
        if Path(path).name == "ps":
            raise PermissionError(1, "Operation not permitted", str(path))
        chmod(path, mode, **kwargs)

    monkeypatch.setattr(os, "chmod", refusing)

    counts = remodes(image, [Tree(reference)])

    assert counts.refused == ["bin/ps"]
    assert counts.changed == 1
    assert _mode(image / "private/var/tmp") == 0o1777
    assert _mode(image / "bin/ps") == 0o755


def test_remodes_refuses_to_work_without_a_tree(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no tree"):
        remodes(_image(tmp_path), [])


def test_main_counts_aloud_and_refuses_to_run_without_a_tree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    reference, image = _reference(tmp_path), _image(tmp_path)

    assert main([str(image), str(reference)]) == 0

    out = capsys.readouterr().out
    assert "2 entry changed" in out
    assert "7 already as expected" in out
    assert str(reference) in out
    assert main([str(image)]) == 2
    assert "usage:" in capsys.readouterr().err


def test_main_says_a_tree_it_cannot_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(_image(tmp_path)), str(tmp_path / "nowhere")]) == 2

    assert "tools.tvosroot.tvosroot_display:" in capsys.readouterr().err


def test_main_fails_when_a_mode_could_not_be_set(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    reference, image = _reference(tmp_path), _image(tmp_path)

    def refusing(path: Path, mode: int, **kwargs: int) -> None:
        raise PermissionError(1, "Operation not permitted", str(path))

    monkeypatch.setattr(os, "chmod", refusing)

    assert main([str(image), str(reference)]) == 1

    assert "the mode of /private/var/tmp could not be set" in capsys.readouterr().err
