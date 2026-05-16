import os
from typing import Any

import requests
from dotenv import load_dotenv
from InquirerPy import inquirer
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

load_dotenv()

console = Console()

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_USERNAME = os.getenv("GITHUB_USERNAME")

if not GITHUB_TOKEN:
    raise RuntimeError("GITHUB_TOKEN est manquant dans le fichier .env")

if not GITHUB_USERNAME:
    raise RuntimeError("GITHUB_USERNAME est manquant dans le fichier .env")

HEADERS = {
    "Authorization": f"Bearer {GITHUB_TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}

PREFIXES_TO_REMOVE = [
    "oc-",
    "lw-",
    "lewagon-",
    "openclassrooms-",
]


def fetch_repos() -> list[dict[str, Any]]:
    repos: list[dict[str, Any]] = []
    page = 1

    while True:
        response = requests.get(
            "https://api.github.com/user/repos",
            headers=HEADERS,
            params={
                "per_page": 100,
                "page": page,
                "sort": "created",
                "direction": "asc",
                "affiliation": "owner",
            },
            timeout=20,
        )

        response.raise_for_status()
        data = response.json()

        if not data:
            break

        repos.extend(data)
        page += 1

    return repos


def rename_repo(old_name: str, new_name: str) -> dict[str, Any]:
    response = requests.patch(
        f"https://api.github.com/repos/{GITHUB_USERNAME}/{old_name}",
        headers=HEADERS,
        json={"name": new_name},
        timeout=20,
    )

    response.raise_for_status()
    return response.json()


def clean_existing_prefix(repo_name: str) -> str:
    for prefix in PREFIXES_TO_REMOVE:
        if repo_name.startswith(prefix):
            return repo_name.removeprefix(prefix)

    return repo_name


def build_prefixed_name(prefix: str, repo_name: str) -> str:
    clean_name = clean_existing_prefix(repo_name)
    return f"{prefix}{clean_name}"


def display_repo(repo: dict[str, Any], index: int, total: int) -> None:
    table = Table(box=box.ROUNDED, show_header=False)
    table.add_column("Champ", style="bold cyan", width=14)
    table.add_column("Valeur", overflow="fold")

    table.add_row("Repo", f"[bold blue]{repo['name']}[/bold blue]")
    table.add_row("Progression", f"{index}/{total}")
    table.add_row("Visibilité", "private" if repo["private"] else "public")
    table.add_row("Langage", repo.get("language") or "N/A")
    table.add_row("Description", repo.get("description") or "")
    table.add_row("URL", repo["html_url"])

    console.print()
    console.print(
        Panel(
            table,
            title="[bold]GitHub Repository[/bold]",
            border_style="blue",
        )
    )


def display_summary(renamed: list[tuple[str, str]], skipped: list[str]) -> None:
    console.print("\n[bold green]Résumé[/bold green]")

    table = Table(box=box.ROUNDED)
    table.add_column("Type", style="bold")
    table.add_column("Nombre")

    table.add_row("Repos renommés", str(len(renamed)))
    table.add_row("Repos ignorés", str(len(skipped)))

    console.print(table)

    if renamed:
        renamed_table = Table(title="Repos renommés", box=box.ROUNDED)
        renamed_table.add_column("Ancien nom", style="red")
        renamed_table.add_column("Nouveau nom", style="green")

        for old_name, new_name in renamed:
            renamed_table.add_row(old_name, new_name)

        console.print(renamed_table)


def main() -> None:
    console.print("[bold blue]GitHub Repo Cleaner[/bold blue]")
    console.print("Chargement de tes repositories...\n")

    try:
        repos = fetch_repos()
    except requests.HTTPError as error:
        console.print("[bold red]Erreur GitHub lors du chargement des repos.[/bold red]")
        console.print(error.response.status_code, error.response.text)
        return

    console.print(f"[bold green]{len(repos)} repos trouvés.[/bold green]")

    renamed: list[tuple[str, str]] = []
    skipped: list[str] = []

    for index, repo in enumerate(repos, start=1):
        old_name = repo["name"]

        display_repo(repo, index, len(repos))

        action = inquirer.select(
            message="Que veux-tu faire avec ce repo ?",
            choices=[
                {"name": "OpenClassrooms → préfixer avec oc-", "value": "oc"},
                {"name": "Le Wagon → préfixer avec lw-", "value": "lw"},
                {"name": "Projet perso → préfixer avec perso-", "value": "perso"},
                {"name": "Nom personnalisé", "value": "custom"},
                {"name": "Ne pas toucher", "value": "skip"},
                {"name": "Quitter", "value": "quit"},
            ],
        ).execute()

        if action == "quit":
            console.print("[yellow]Arrêt du script.[/yellow]")
            break

        if action == "skip":
            skipped.append(old_name)
            console.print(f"[yellow]Repo ignoré :[/yellow] {old_name}")
            continue

        if action == "oc":
            new_name = build_prefixed_name("oc-", old_name)
        elif action == "lw":
            new_name = build_prefixed_name("lw-", old_name)
        elif action == "perso":
            new_name = build_prefixed_name("perso-", old_name)
        else:
            new_name = inquirer.text(
                message="Nouveau nom du repo :",
                default=old_name,
            ).execute().strip()

        if not new_name:
            console.print("[red]Nom vide, repo ignoré.[/red]")
            skipped.append(old_name)
            continue

        if new_name == old_name:
            console.print("[yellow]Même nom, aucun changement.[/yellow]")
            skipped.append(old_name)
            continue

        confirm = inquirer.confirm(
            message=f"Confirmer le renommage : {old_name} → {new_name} ?",
            default=False,
        ).execute()

        if not confirm:
            console.print("[yellow]Renommage annulé.[/yellow]")
            skipped.append(old_name)
            continue

        try:
            rename_repo(old_name, new_name)
            renamed.append((old_name, new_name))
            console.print(
                f"[green]✅ Renommé :[/green] [bold]{old_name}[/bold] → [bold]{new_name}[/bold]"
            )
        except requests.HTTPError as error:
            console.print(f"[bold red]❌ Erreur GitHub pour {old_name}[/bold red]")
            console.print(error.response.status_code, error.response.text)

    display_summary(renamed, skipped)


if __name__ == "__main__":
    main()