"""
MKV Track Extractor

Extracts all tracks from an MKV file into separate files using mkvextract.
"""

import subprocess
import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(help="Extract all tracks from an MKV file into separate files.")
console = Console()


@app.command()
def main(
    mkv_file: Annotated[
        Path,
        typer.Argument(
            exists=True,
            file_okay=True,
            dir_okay=False,
            readable=True,
            help="Input MKV file to extract tracks from"
        )
    ],
    output_dir: Annotated[
        Path | None,
        typer.Option(
            "--output", "-o",
            help="Output directory for extracted tracks (default: <filename>_extracted)"
        )
    ] = None,
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose", "-v",
            help="Show detailed track information in a table"
        )
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run", "-n",
            help="Show what would be extracted without actually extracting"
        )
    ] = False,
):
    """
    Extract all tracks from an MKV file into separate files.

    This tool uses mkvextract to extract video, audio, and subtitle tracks
    from MKV containers, saving each track to an appropriately named file.
    """
    if not check_mkvtoolnix():
        console.print("[red]Error: mkvtoolnix is not installed or not in PATH[/red]")
        raise typer.Exit(code=1)

    output_dir = determine_output_dir(mkv_file, output_dir)

    if not dry_run:
        output_dir.mkdir(parents=True, exist_ok=True)

    console.print(f"[cyan]Analyzing '{mkv_file}'...[/cyan]")
    tracks = get_tracks(mkv_file)

    if not tracks:
        console.print("[yellow]No tracks found in the MKV file[/yellow]")
        raise typer.Exit(code=0)

    console.print(f"[green]Found {len(tracks)} track(s)[/green]\n")

    track_outputs = build_track_outputs(mkv_file, tracks, output_dir)
    display_tracks(tracks, track_outputs, verbose)

    if dry_run:
        console.print(f"\n[yellow]DRY RUN: Would extract tracks to '{output_dir}'[/yellow]")
        console.print("[yellow]No files were created.[/yellow]")
    else:
        execute_extraction(mkv_file, track_outputs, output_dir)


def check_mkvtoolnix() -> bool:
    """Check if mkvmerge and mkvextract are available."""
    try:
        subprocess.run(['mkvmerge', '--version'],
                      capture_output=True, check=True)
        subprocess.run(['mkvextract', '--version'],
                      capture_output=True, check=True)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def determine_output_dir(mkv_file: Path, output_dir: Path | None) -> Path:
    """Determine the output directory path."""
    if output_dir is None:
        return mkv_file.parent / f"{mkv_file.stem}_extracted"
    return output_dir


def get_tracks(mkv_file: Path) -> list[dict]:
    """Get information about all tracks in the MKV file."""
    try:
        result = subprocess.run(
            ['mkvmerge', '-J', str(mkv_file)],
            capture_output=True,
            text=True,
            check=True
        )
        info = json.loads(result.stdout)
        return info.get('tracks', [])
    except subprocess.CalledProcessError as e:
        console.print(f"[red]Error reading MKV file: {e}[/red]")
        raise typer.Exit(code=1)


def get_video_extension(codec: str) -> str:
    """Get file extension for video codec."""
    match codec:
        case _ if 'avc' in codec or 'h264' in codec:
            return 'h264'
        case _ if 'hevc' in codec or 'h265' in codec:
            return 'h265'
        case _ if 'vp9' in codec:
            return 'ivf'
        case _ if 'vp8' in codec:
            return 'ivf'
        case _ if 'av1' in codec:
            return 'ivf'
        case _:
            return 'avi'


def get_audio_extension(codec: str) -> str:
    """Get file extension for audio codec."""
    match codec:
        case _ if 'aac' in codec:
            return 'aac'
        case _ if 'ac-3' in codec or 'ac3' in codec:
            return 'ac3'
        case _ if 'dts' in codec:
            return 'dts'
        case _ if 'opus' in codec:
            return 'opus'
        case _ if 'vorbis' in codec:
            return 'ogg'
        case _ if 'flac' in codec:
            return 'flac'
        case _ if 'mp3' in codec:
            return 'mp3'
        case _ if 'truehd' in codec:
            return 'truehd'
        case _:
            return 'audio'


def get_subtitle_extension(codec: str) -> str:
    """Get file extension for subtitle codec."""
    match codec:
        case _ if 'subrip' in codec or 'srt' in codec:
            return 'srt'
        case _ if 'ass' in codec or 'ssa' in codec:
            return 'ass'
        case _ if 'pgs' in codec or 'hdmv' in codec:
            return 'sup'
        case _ if 'vobsub' in codec:
            return 'sub'
        case _:
            return 'sub'


def get_file_extension(track: dict) -> str:
    """Determine the appropriate file extension for a track."""
    codec = track.get('codec', '').lower()
    track_type = track.get('type', '').lower()

    match track_type:
        case 'video':
            return get_video_extension(codec)
        case 'audio':
            return get_audio_extension(codec)
        case 'subtitles':
            return get_subtitle_extension(codec)
        case _:
            return 'track'


def sanitize_track_name(track_name: str) -> str:
    """Sanitize track name for use in filename."""
    safe_name = "".join(
        c for c in track_name
        if c.isalnum() or c in (' ', '-', '_')
    ).strip()
    return safe_name


def build_output_filename(mkv_file: Path, track: dict, output_dir: Path) -> Path:
    """Build the output filename for a track."""
    track_id = track['id']
    track_type = track.get('type', 'unknown')
    language = track.get('properties', {}).get('language', 'und')
    track_name = track.get('properties', {}).get('track_name', '')
    extension = get_file_extension(track)

    name_parts = [mkv_file.stem, f"track{track_id}", track_type]

    if language != 'und':
        name_parts.append(language)

    if track_name:
        safe_name = sanitize_track_name(track_name)
        if safe_name:
            name_parts.append(safe_name)

    filename = f"{'_'.join(name_parts)}.{extension}"
    return output_dir / filename


def build_track_outputs(
    mkv_file: Path,
    tracks: list[dict],
    output_dir: Path
) -> list[tuple[int, Path]]:
    """Build list of (track_id, output_path) tuples."""
    return [
        (track['id'], build_output_filename(mkv_file, track, output_dir))
        for track in tracks
    ]


def create_track_table(tracks: list[dict], track_outputs: list[tuple[int, Path]]) -> Table:
    """Create a Rich table displaying track information."""
    table = Table(title="Tracks")
    table.add_column("ID", style="cyan", no_wrap=True)
    table.add_column("Type", style="magenta")
    table.add_column("Codec", style="yellow")
    table.add_column("Language", style="green")
    table.add_column("Name", style="blue")
    table.add_column("Output File", style="white")

    output_map = {track_id: path for track_id, path in track_outputs}

    for track in tracks:
        track_id = track['id']
        track_type = track.get('type', 'unknown')
        codec = track.get('codec', 'unknown')
        language = track.get('properties', {}).get('language', 'und')
        track_name = track.get('properties', {}).get('track_name', '')
        output_file = output_map[track_id]

        table.add_row(
            str(track_id),
            track_type,
            codec,
            language,
            track_name or "-",
            output_file.name
        )

    return table


def display_tracks(
    tracks: list[dict],
    track_outputs: list[tuple[int, Path]],
    verbose: bool
):
    """Display track information to the console."""
    if verbose:
        table = create_track_table(tracks, track_outputs)
        console.print(table)
    else:
        output_map = {track_id: path for track_id, path in track_outputs}
        for track in tracks:
            track_id = track['id']
            track_type = track.get('type', 'unknown')
            codec = track.get('codec', 'unknown')
            output_file = output_map[track_id]
            console.print(
                f"Track {track_id}: [magenta]{track_type}[/magenta] "
                f"([yellow]{codec}[/yellow]) -> {output_file.name}"
            )


def execute_extraction(mkv_file: Path, track_outputs: list[tuple[int, Path]], output_dir: Path):
    """Execute mkvextract to extract tracks."""
    cmd = ['mkvextract', str(mkv_file), 'tracks']

    for track_id, output_path in track_outputs:
        cmd.append(f"{track_id}:{output_path}")

    console.print(f"\n[cyan]Extracting tracks to '{output_dir}'...[/cyan]")

    try:
        subprocess.run(cmd, check=True)
        console.print("\n[green]✓ Extraction complete![/green]")
        console.print(f"All tracks saved to: [cyan]{output_dir}[/cyan]")
    except subprocess.CalledProcessError as e:
        console.print(f"\n[red]Error during extraction: {e}[/red]")
        raise typer.Exit(code=1)


if __name__ == '__main__':
    app()
