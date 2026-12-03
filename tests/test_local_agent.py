from local_agent.cli import build_parser


def test_cli_requires_explicit_command():
    parser = build_parser()
    args = parser.parse_args(["import", "preview", "reviews.csv"])
    assert args.command == "import"
    assert args.import_command == "preview"
    assert args.file == "reviews.csv"


def test_csv_import_requires_explicit_permission_flag():
    parser = build_parser()
    args = parser.parse_args(["import", "csv", "reviews.csv"])
    assert args.confirm_permission is False
