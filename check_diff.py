import logging
import pathlib
from decimal import Decimal, InvalidOperation, ROUND_FLOOR

FIELD_COUNT = 5
# Filenames are raw bytes; surrogateescape lets non-UTF-8 names round-trip to the output files.
FILE_ENCODING = "utf-8"
FILE_ERRORS = "surrogateescape"

logger = logging.getLogger(__name__)


def _parse_ls_result(ls_result_path):
    records = {}
    pending = None
    pending_lineno = None

    # newline="\n" keeps "\r" inside filenames instead of treating it as a line break.
    with open(ls_result_path, "r", encoding=FILE_ENCODING, errors=FILE_ERRORS, newline="\n") as f:
        for lineno, raw_line in enumerate(f, 1):
            line = raw_line[:-1] if raw_line.endswith("\n") else raw_line

            if pending is None:
                if line == "":
                    continue
                pending_lineno = lineno
            else:
                line = f"{pending}\n{line}"

            # Owner and group never contain tabs, so split from the right to allow tabs in paths.
            fields = line.rsplit("\t", FIELD_COUNT - 1)
            if len(fields) < FIELD_COUNT:
                pending = line
                continue

            path, mtime_epoch, size, owner, group = fields
            if pending is not None:
                pending = None
                logger.error("%s:%d-%d: filename contains a newline, skipped: %r",
                             ls_result_path, pending_lineno, lineno, path)
                continue

            try:
                mtime_sec = int(Decimal(mtime_epoch).to_integral_value(rounding=ROUND_FLOOR))
                int(size)
            except (InvalidOperation, ValueError):
                logger.error("%s:%d: invalid mtime or size, skipped: %r",
                             ls_result_path, lineno, line)
                continue

            records[path] = {
                "mtime_epoch": mtime_epoch,
                "mtime_sec": mtime_sec,
                "size": size,
                "owner": owner,
                "group": group
            }

    if pending is not None:
        logger.error("%s:%d: incomplete line at end of file, skipped: %r",
                     ls_result_path, pending_lineno, pending)

    return records


def build_ls_result_list(raw_result_dir, identifier=None):
    result = {}
    raw_result_dir = pathlib.Path(raw_result_dir)
    if identifier is None:
        identifier_dirs = [path for path in raw_result_dir.glob("*") if path.is_dir()]
    else:
        identifier_dirs = [raw_result_dir / identifier]

    for identifier_dir in identifier_dirs:
        identifier = identifier_dir.name
        source_path = identifier_dir / "source" / "ls_result.txt"
        destination_path = identifier_dir / "destination" / "ls_result.txt"

        missing = [str(path) for path in (source_path, destination_path) if not path.is_file()]
        if missing:
            logger.error("%s: ls_result.txt not found, skipped: %s", identifier, ", ".join(missing))
            continue

        result[identifier] = {
            "source": _parse_ls_result(source_path),
            "destination": _parse_ls_result(destination_path)
        }

    return result


def _record_values(record):
    return (record["mtime_sec"], record["size"], record["owner"], record["group"])


def _format_record(path, record):
    return f"{path} {record['mtime_epoch']} {record['size']} {record['owner']} {record['group']}"


def _write_lines(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{line}\n" for line in lines), encoding=FILE_ENCODING, errors=FILE_ERRORS)


def write_diff_results(ls_result_list, results_dir):
    results_dir = pathlib.Path(results_dir)

    for identifier, sides in ls_result_list.items():
        source = sides["source"]
        destination = sides["destination"]
        source_paths = set(source)
        destination_paths = set(destination)

        source_only = sorted(source_paths - destination_paths)
        destination_only = sorted(destination_paths - source_paths)

        exists_dir = results_dir / identifier / "exists_diff"
        _write_lines(exists_dir / "source_only.txt", source_only)
        _write_lines(exists_dir / "destination_only.txt", destination_only)

        file_diff_lines = []
        source_updated = []
        for path in sorted(source_paths & destination_paths):
            src = source[path]
            dst = destination[path]
            if _record_values(src) == _record_values(dst):
                continue

            file_diff_lines.append(f"- {_format_record(path, src)}")
            file_diff_lines.append(f"+ {_format_record(path, dst)}")
            if dst["mtime_sec"] <= src["mtime_sec"]:
                source_updated.append(path)

        _write_lines(results_dir / identifier / "file_diff" / "file_diff.txt", file_diff_lines)

        illegals_dir = results_dir / identifier / "illegals"
        _write_lines(illegals_dir / "source_only.txt", source_only)
        _write_lines(illegals_dir / "source_updated.txt", source_updated)


if __name__ == "__main__":
    base_dir = pathlib.Path(__file__).resolve().parent
    raw_result_dir = base_dir / "raw_results"
    results_dir = base_dir / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(results_dir / "error.log", encoding="utf-8"),
        ],
    )
    identifiers = sorted(path.name for path in raw_result_dir.iterdir() if path.is_dir())

    for identifier in identifiers:
        ls_result_list = build_ls_result_list(raw_result_dir, identifier)
        write_diff_results(ls_result_list, results_dir)
        del ls_result_list




