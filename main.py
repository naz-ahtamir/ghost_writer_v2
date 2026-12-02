"""Main interactive CLI entry point for GhostWriter AI."""

import os
import sys
from pathlib import Path
from typing import Optional

from rich.panel import Panel
from rich.table import Table
from rich.prompt import Prompt, IntPrompt, Confirm

import config
from cli.ui import (
    console,
    print_banner,
    print_header,
    display_characters_table,
    display_chapters_table,
)
from cli.wizard import run_new_novel_wizard
from cli.chapter_flow import (
    write_chapter_flow,
    audit_chapter_flow,
    view_chapter_flow,
    illustrate_chapter_flow,
)
from core.llm import LLMClient
from core.project import ProjectManager, NovelProject
from agents.exporter import (
    NovelExporter,
    get_local_reader_url,
    open_file_in_viewer,
    sync_project_to_public_downloads,
)


def _get_provider_display_name(provider: str) -> str:
    """Return human-readable label for AI provider."""
    return {
        "grok": "xAI Grok (API)",
        "grok_web": "Web AI Bridge (OpenRouter NousResearch / Sao10k / Grok Web - Gratis)",
        "ollama": "Ollama PC / Tailscale (Gratis & Uncensored)",
        "openrouter": "OpenRouter (Hermes 4/3)",
        "gemini": "Google Gemini",
    }.get(provider.lower(), provider)


def _show_grok_web_bridge_info() -> None:
    """Start local Web Bridge server and display setup / dashboard URL."""
    from core.web_bridge import bridge_manager

    bridge_url = bridge_manager.get_bridge_url()
    userscript_url = f"{bridge_url}/grok_web_bridge.user.js"
    connected = bridge_manager.is_userscript_connected()
    status_str = (
        "[bold green]🟢 Terhubung ke Tab grok.com (Mode Otomatis Siap)[/bold green]"
        if connected
        else "[bold yellow]🟡 Menunggu Koneksi Tab grok.com / Mode Relay Manual Siap[/bold yellow]"
    )
    console.print(Panel(
        f"[bold cyan]Status Jembatan Web Grok:[/bold cyan] {status_str}\n\n"
        f"🌐 [bold]Dashboard & Kontrol Bridge:[/bold] [bold cyan]{bridge_url}[/bold cyan]\n"
        f"⚡ [bold]Link Install Userscript (Tampermonkey):[/bold] [bold green]{userscript_url}[/bold green]\n\n"
        f"[dim]Cara Pakai:\n"
        f"• Otomatis Penuh: Pasang Tampermonkey di browser, buka {userscript_url}, lalu buka https://grok.com\n"
        f"• Tanpa Ekstensi: Buka {bridge_url} di browser untuk Salin Prompt & Tempel Balasan dari grok.com[/dim]",
        title="👻 xAI Grok Web Bridge (Gratis Tanpa API Key)",
        border_style="cyan",
    ))


def manage_settings(llm: LLMClient) -> None:
    """Configure AI provider, API key, and model."""
    print_header("⚙️ Pengaturan AI Engine & Model", "Konfigurasi xAI Grok Web (Gratis) / Grok API / OpenRouter / Gemini")

    prov = llm.provider
    prov_name = _get_provider_display_name(prov)
    if prov == "grok_web":
        curr_key = "[Tanpa API Key - Gratis via Web Bridge]"
    elif prov == "ollama":
        curr_key = f"[Tanpa API Key - Server: {config.get_ollama_url()}]"
    else:
        curr_key = llm.api_key or "[Belum Diisi]"
    img_prov = config.get_image_provider()
    img_model = config.get_image_model(img_prov)
    grok_effort = config.get_grok_reasoning_effort()
    usage_stats = llm.get_cumulative_usage()

    console.print(f"[bold]Provider AI Teks saat ini:[/bold] [bold cyan]{prov_name}[/bold cyan]")
    console.print(f"[bold]Model Teks saat ini:[/bold] [bold green]{llm.model}[/bold green]")
    console.print(f"[bold]API Key saat ini:[/bold] {curr_key}")
    console.print(f"[bold]Intensitas Penalaran Grok:[/bold] [bold yellow]{grok_effort.upper()}[/bold yellow] [dim]('low' sangat hemat token & cepat)[/dim]")
    console.print(f"[bold]Engine Ilustrasi Gambar:[/bold] [bold magenta]{img_prov.upper()}[/bold magenta] [dim]({img_model})[/dim]")

    if prov == "grok_web":
        _show_grok_web_bridge_info()

    if usage_stats.get("requests_count", 0) > 0:
        p_tok = usage_stats["prompt_tokens"]
        c_tok = usage_stats["cached_tokens"]
        hit_pct = usage_stats["cache_hit_rate"]
        out_tok = usage_stats["completion_tokens"]
        r_tok = usage_stats["reasoning_tokens"]
        tot_tok = usage_stats["total_tokens"]
        console.print(
            f"[bold dim]📊 Penggunaan Token Sesi ({usage_stats['requests_count']} request):[/bold dim] "
            f"[dim]Prompt: {p_tok:,} (Cached: {c_tok:,} | {hit_pct:.1f}%) | "
            f"Output: {out_tok:,} (Reasoning: {r_tok:,}) | Total: {tot_tok:,}[/dim]"
        )

    console.print("\n[bold cyan]Opsi Pengaturan:[/bold cyan]")
    console.print("  [white]1.[/white] Ganti Provider AI Teks (Web Bridge / Ollama PC-Tailscale / Grok API / OpenRouter / Gemini)")
    console.print("  [white]2.[/white] Ubah API Key / URL Server Ollama (atau Buka Dashboard Web Bridge)")
    console.print("  [white]3.[/white] Ganti Model AI Teks")
    console.print("  [white]4.[/white] Ganti Engine & Model Ilustrasi Gambar (Perchance Web / FLUX.1 / Grok / Gemini / Local SD)")
    console.print("  [white]5.[/white] Atur Intensitas Penalaran Grok (Reasoning Effort: low / medium / high)")
    console.print("  [white]6.[/white] Reset Statistik Penggunaan Token Sesi")
    console.print("  [white]7.[/white] Kembali")

    opt = Prompt.ask("\nPilih opsi", choices=["1", "2", "3", "4", "5", "6", "7"], default="7")
    if opt == "1":
        console.print("\n[bold cyan]Pilih Provider AI Teks:[/bold cyan]")
        console.print("  [white]1.[/white] [bold green]Web AI Bridge (Gratis / Tanpa API Key)[/bold green] (OpenRouter Web / Grok Web)")
        console.print("  [white]2.[/white] [bold magenta]Ollama PC / Tailscale IP (Gratis, 0 Limit & Uncensored)[/bold magenta] (e.g. http://100.x.y.z:11434)")
        console.print("  [white]3.[/white] [bold cyan]xAI Grok API[/bold cyan] (Resmi via GROK_API_KEY)")
        console.print("  [white]4.[/white] [bold yellow]OpenRouter (Nous Hermes 4 / Hermes 3)[/bold yellow] (Sangat patuh & minim sensor)")
        console.print("  [white]5.[/white] [bold blue]Google Gemini[/bold blue] (Gratis via Google AI Studio)")
        prov_choice = Prompt.ask("Pilih provider (1-5)", choices=["1", "2", "3", "4", "5"], default="2")
        new_prov = {"1": "grok_web", "2": "ollama", "3": "grok", "4": "openrouter", "5": "gemini"}[prov_choice]
        new_name = _get_provider_display_name(new_prov)
        new_key = config.get_api_key(new_prov)
        new_model = config.get_active_model(new_prov)
        ollama_url = config.get_ollama_url()
        if new_prov == "ollama":
            ollama_url = Prompt.ask(
                "[bold cyan]Masukkan URL Server Ollama (lokal http://127.0.0.1:11434 atau IP Tailscale PC http://100.x.y.z:11434)[/bold cyan]",
                default=ollama_url,
            ).strip().rstrip("/")
        config.save_settings(provider=new_prov, api_key=new_key, model=new_model, ollama_url=ollama_url)
        llm.set_provider(new_prov, api_key=new_key, model=new_model)
        console.print(f"[bold green]✓ Provider berhasil diubah ke {new_name} ({llm.model})![/bold green]")
        if new_prov == "ollama":
            from core.llm import fetch_available_ollama_models
            with console.status(f"[bold cyan]Memeriksa koneksi ke Ollama ({ollama_url})...[/bold cyan]"):
                found_models = fetch_available_ollama_models(ollama_url)
            if found_models:
                console.print(f"[bold green]✓ Terhubung ke Ollama! Model terdeteksi: {', '.join(found_models)}[/bold green]")
            else:
                console.print(f"[bold yellow]⚠️ Belum mendapat respons dari {ollama_url}. Pastikan Ollama aktif (OLLAMA_HOST=0.0.0.0:11434) & Tailscale terhubung.[/bold yellow]")
        elif new_prov == "grok_web":
            _show_grok_web_bridge_info()
            from core.web_bridge import bridge_manager
            import webbrowser
            if Confirm.ask("Buka Dashboard Grok Web Bridge di browser sekarang?", default=True):
                webbrowser.open(bridge_manager.get_bridge_url())
        elif not new_key:
            console.print("[yellow]⚠️ API Key untuk provider ini belum diisi. Silakan pilih opsi 2 untuk memasukkannya.[/yellow]")

    elif opt == "2":
        if llm.provider == "grok_web":
            _show_grok_web_bridge_info()
            from core.web_bridge import bridge_manager
            import webbrowser
            if Confirm.ask("Buka Dashboard Grok Web Bridge di browser sekarang?", default=True):
                webbrowser.open(bridge_manager.get_bridge_url())
            return
        if llm.provider == "ollama":
            new_url = Prompt.ask(
                "[bold cyan]Masukkan URL Server Ollama (misal http://100.x.y.z:11434)[/bold cyan]",
                default=config.get_ollama_url(),
            ).strip().rstrip("/")
            if new_url:
                config.save_settings(provider="ollama", api_key="", model=llm.model, ollama_url=new_url)
                llm.set_provider("ollama", api_key="", model=llm.model)
                console.print(f"[bold green]✓ URL Server Ollama diperbarui ke: {new_url}[/bold green]")
            return
        prov_meta = {
            "grok": ("xAI (Grok)", "https://console.x.ai"),
            "openrouter": ("OpenRouter", "https://openrouter.ai/keys"),
            "gemini": ("Google Gemini", "https://aistudio.google.com/app/apikey"),
        }
        prov_label, url_help = prov_meta.get(llm.provider, ("AI", ""))
        console.print(f"[dim]Dapatkan key di: {url_help}[/dim]")
        new_key = Prompt.ask(f"[bold cyan]Masukkan {prov_label} API Key baru[/bold cyan]")
        if new_key.strip():
            config.save_settings(provider=llm.provider, api_key=new_key.strip(), model=llm.model)
            llm.set_api_key(new_key.strip(), llm.model)
            console.print(f"[bold green]✓ {prov_label} API Key berhasil disimpan![/bold green]")

    elif opt == "3":
        if llm.provider == "ollama":
            from core.llm import fetch_available_ollama_models
            with console.status(f"[bold cyan]Memeriksa model Ollama di {config.get_ollama_url()}...[/bold cyan]"):
                live = fetch_available_ollama_models(config.get_ollama_url())
            models = live if live else config.get_models_for_provider("ollama")
        elif llm.provider == "grok" and llm.api_key:
            from core.llm import fetch_available_grok_models
            with console.status("[bold cyan]Memeriksa model aktif di akun xAI Anda...[/bold cyan]"):
                live = fetch_available_grok_models(llm.api_key)
            models = live if live else config.get_models_for_provider(llm.provider)
        elif llm.provider == "gemini" and llm.api_key:
            from core.llm import fetch_available_gemini_models
            with console.status("[bold cyan]Memeriksa model aktif di akun Google Gemini Anda...[/bold cyan]"):
                live = fetch_available_gemini_models(llm.api_key)
            models = live if live else config.get_models_for_provider(llm.provider)
        else:
            models = config.get_models_for_provider(llm.provider)
        console.print(f"\nPilihan Model {prov_name} yang tersedia:")
        for idx, m in enumerate(models, 1):
            console.print(f"  {idx}. [cyan]{m}[/cyan]")
        choice = IntPrompt.ask("Pilih nomor model", default=1)
        if 1 <= choice <= len(models):
            selected_model = models[choice - 1]
            config.save_settings(provider=llm.provider, api_key=llm.api_key, model=selected_model)
            llm.model = selected_model
            console.print(f"[bold green]✓ Model diubah ke: {selected_model}[/bold green]")

    elif opt == "4":
        console.print("\n[bold cyan]Pilih Engine Pembuat Gambar Ilustrasi:[/bold cyan]")
        console.print("  [white]1.[/white] [bold green]Perchance Web (perchance.org)[/bold green] (Gratis via Browser Bridge, Tanpa API Key & Minim Sensor)")
        console.print("  [white]2.[/white] [bold cyan]FLUX.1 / Pollinations Realism Cluster[/bold cyan] (Gratis Tanpa API Key & Tanpa Browser)")
        console.print("  [white]3.[/white] [bold blue]xAI Grok Image[/bold blue] (grok-2-image via GROK_API_KEY)")
        console.print("  [white]4.[/white] [bold yellow]Google Gemini / Imagen 3[/bold yellow] (via GEMINI_API_KEY)")
        console.print("  [white]5.[/white] [bold magenta]Local Stable Diffusion WebUI / Forge API[/bold magenta] (100% Lokal & Uncensored)")
        eng_opt = Prompt.ask("Pilih nomor engine (1-5)", choices=["1", "2", "3", "4", "5"], default="1")
        prov_map = {"1": "perchance_web", "2": "pollinations", "3": "grok", "4": "gemini", "5": "local_sd"}
        chosen_prov = prov_map[eng_opt]
        models = config.get_image_models_for_provider(chosen_prov)
        chosen_model = models[0]
        if len(models) > 1:
            for idx, m in enumerate(models, 1):
                console.print(f"    {idx}. [cyan]{m}[/cyan]")
            m_idx = IntPrompt.ask("Pilih model gambar", default=1)
            if 1 <= m_idx <= len(models):
                chosen_model = models[m_idx - 1]
        sd_url = config.get_sd_api_url()
        if chosen_prov == "local_sd":
            sd_url = Prompt.ask("Masukkan URL API Stable Diffusion Lokal", default=sd_url)
        config.save_image_settings(chosen_prov, chosen_model, sd_url)
        console.print(f"[bold green]✓ Engine Ilustrasi diubah ke: {chosen_prov.upper()} ({chosen_model})[/bold green]")

    elif opt == "5":
        console.print("\n[bold cyan]Atur Intensitas Penalaran xAI Grok (Reasoning Effort):[/bold cyan]")
        console.print("  [bold green]1. Low[/bold green]    - [bold](Rekomendasi Utama)[/bold] Sangat hemat token, respons cepat, cocok untuk novel & JSON.")
        console.print("  [bold yellow]2. Medium[/bold yellow] - Keseimbangan penalaran standar.")
        console.print("  [bold red]3. High[/bold red]   - Penalaran mendalam maksimum (memakai ratusan token output ekstra).")
        eff_choice = Prompt.ask("Pilih level reasoning effort", choices=["1", "2", "3"], default="1")
        eff_map = {"1": "low", "2": "medium", "3": "high"}
        chosen_eff = eff_map[eff_choice]
        config.save_grok_reasoning_effort(chosen_eff)
        console.print(f"[bold green]✓ Intensitas penalaran Grok berhasil diatur ke: {chosen_eff.upper()}[/bold green]")

    elif opt == "6":
        llm.reset_cumulative_usage()
        console.print("[bold green]✓ Statistik penggunaan token sesi berhasil di-reset![/bold green]")


def delete_project_flow(current_project: Optional[NovelProject] = None) -> Optional[NovelProject]:
    """Interactive flow to permanently delete an existing novel project."""
    projects = ProjectManager.list_projects()
    if not projects:
        console.print("[yellow]Belum ada proyek novel yang tersimpan untuk dihapus.[/yellow]")
        return current_project

    table = Table(title="🗑️ Hapus Proyek Novel", border_style="red")
    table.add_column("No", justify="center", style="bold red")
    table.add_column("Judul Novel", style="bold white")
    table.add_column("Genre", style="green")
    table.add_column("Penulis", style="yellow")
    table.add_column("Folder (Slug)", style="dim")

    for idx, p in enumerate(projects, 1):
        table.add_row(
            str(idx),
            p.get("title", "Tanpa Judul"),
            p.get("genre", "-"),
            p.get("author", "-"),
            p.get("slug", "-"),
        )
    console.print(table)

    raw_choice = Prompt.ask("\nPilih nomor proyek yang ingin DIHAPUS (atau 'b' untuk batal)", default="b").strip()
    if raw_choice.lower() in ("b", "batal", "0", ""):
        console.print("[dim]Penghapusan proyek dibatalkan.[/dim]")
        return current_project

    if raw_choice.isdigit():
        idx = int(raw_choice)
        if 1 <= idx <= len(projects):
            target = projects[idx - 1]
            slug = target.get("slug", "")
            title = target.get("title", slug)

            confirm = Confirm.ask(
                f"[bold red]⚠️ PERINGATAN: Apakah Anda yakin ingin menghapus seluruh data novel '{title}' secara permanen?[/bold red]",
                default=False
            )
            if confirm:
                if ProjectManager.delete_project(slug):
                    console.print(f"[bold green]✓ Proyek '{title}' berhasil dihapus dari perangkat![/bold green]")
                    if current_project and current_project.project_dir.name == slug:
                        console.print("[dim yellow]📍 Proyek aktif saat ini telah di-reset (kosong).[/dim yellow]")
                        return None
                else:
                    console.print(f"[bold red]❌ Gagal menghapus folder proyek '{slug}'.[/bold red]")
            else:
                console.print("[yellow]Penghapusan dibatalkan.[/yellow]")
        else:
            console.print("[yellow]Nomor proyek di luar daftar.[/yellow]")
    else:
        console.print("[yellow]Pilihan tidak valid.[/yellow]")

    return current_project


def select_existing_project(llm: Optional[LLMClient] = None, current_project: Optional[NovelProject] = None) -> Optional[NovelProject]:
    """Display list of projects and load selected one, or offer deletion."""
    projects = ProjectManager.list_projects()
    if not projects:
        console.print("[yellow]Belum ada proyek novel yang tersimpan. Silakan buat proyek baru terlebih dahulu.[/yellow]")
        return current_project

    table = Table(title="📚 Daftar Proyek Novel", border_style="cyan")
    table.add_column("No", justify="center", style="bold cyan")
    table.add_column("Judul Novel", style="bold white")
    table.add_column("Genre", style="green")
    table.add_column("Penulis", style="yellow")
    table.add_column("Status Bab & Fondasi", justify="center")

    loaded_projects = []
    for idx, p in enumerate(projects, 1):
        slug = p.get("slug", "")
        project_obj = ProjectManager.load_project(slug)
        loaded_projects.append(project_obj)
        drafted_count = len(project_obj.list_drafted_chapters())
        target_ch = project_obj.metadata.get("target_chapters", 0)

        if not project_obj.is_foundation_complete():
            status_desc = "[bold yellow]⚠️ Fondasi Belum Lengkap[/bold yellow]"
        else:
            status_desc = f"[bold green]{drafted_count}/{target_ch}[/bold green] bab ditulis"

        table.add_row(
            str(idx),
            p.get("title", "Tanpa Judul"),
            p.get("genre", "-"),
            p.get("author", "-"),
            status_desc,
        )

    console.print(table)
    raw_choice = Prompt.ask(
        f"\nPilih nomor proyek untuk dibuka [1-{len(loaded_projects)}] (ketik 'h' untuk Hapus Proyek, 'b' untuk Batal)",
        default="1"
    ).strip()

    if raw_choice.lower() in ("h", "hapus", "delete", "d"):
        return delete_project_flow(current_project)

    if raw_choice.lower() in ("b", "batal", "0", ""):
        return current_project

    if raw_choice.isdigit():
        choice = int(raw_choice)
        if 1 <= choice <= len(loaded_projects):
            project = loaded_projects[choice - 1]
            console.print(f"[bold green]✓ Proyek '{project.metadata.get('title')}' berhasil dibuka![/bold green]")
            if not project.is_foundation_complete():
                missing = ", ".join(project.get_missing_foundation_components())
                console.print(f"[bold yellow]⚠️ Perhatian: Fondasi novel ini belum lengkap ({missing}).[/bold yellow]")
                if llm and Confirm.ask("Apakah Anda ingin melengkapi fondasi novel sekarang?", default=True):
                    from cli.wizard import resume_project_foundation
                    resume_project_foundation(project, llm)
            return project

    console.print("[yellow]Pilihan nomor proyek tidak valid.[/yellow]")
    return current_project


def show_world_and_characters(project: NovelProject, llm: Optional[LLMClient] = None) -> None:
    """View and freely edit story premise, world lore, character bible, and chapter outline."""
    from cli.wizard import manage_foundation_studio, resume_project_foundation

    if not project.is_foundation_complete():
        missing = ", ".join(project.get_missing_foundation_components())
        console.print(f"\n[bold yellow]⚠️ Fondasi novel ini belum lengkap: {missing}[/bold yellow]")
        console.print("  [bold green]1.[/bold green] 🤖 Lengkapi Hanya Bagian yang Belum Ada dengan AI (Data Lain Tetap Aman)")
        console.print("  [bold yellow]2.[/bold yellow] ✏️ Buka Studio Edit Manual (Isi / Edit Bab, Karakter, Cerita & World Bible Sendiri)")
        console.print("  [bold cyan]3.[/bold cyan] 🚪 Kembali")
        c = Prompt.ask("Pilih aksi (1-3)", choices=["1", "2", "3"], default="1")
        if c == "1" and llm:
            resume_project_foundation(project, llm, force_all=False)
        elif c == "2" and llm:
            manage_foundation_studio(project, llm)
        return

    if llm:
        manage_foundation_studio(project, llm)
    else:
        print_header(f"📖 World Lore, Karakter & Alur - {project.metadata.get('title')}")
        if project.is_world_bible_complete():
            wb = project.world_bible
            console.print(Panel(
                f"[bold cyan]Latar:[/bold cyan] {wb.get('setting_name')}\n"
                f"[bold cyan]Atmosfer:[/bold cyan] {wb.get('atmosphere')}\n"
                f"[bold cyan]Aturan / Sistem:[/bold cyan] {wb.get('rules_and_systems')}\n"
                f"[bold cyan]Sejarah / Lore:[/bold cyan] {wb.get('historical_lore')}",
                title="🏛️ World Bible",
                border_style="blue",
            ))
        if project.is_characters_complete():
            display_characters_table(project.characters)
        if project.is_outline_complete():
            display_chapters_table(project.outline.get("chapters", []), project.list_drafted_chapters())


def export_novel_flow(project: NovelProject) -> None:
    """Export the novel to markdown and docx."""
    drafted = project.list_drafted_chapters()
    if not drafted:
        console.print("[red]Belum ada bab yang selesai ditulis untuk diekspor.[/red]")
        return

    console.print("\n[bold cyan]Pilih format ekspor:[/bold cyan]")
    console.print("  [white]1.[/white] 📘 Word (.docx) saja")
    console.print("  [white]2.[/white] 📄 Markdown (.md) saja")
    console.print("  [white]3.[/white] 🌐 HTML Reader (.html) saja")
    console.print("  [white]4.[/white] 📦 Semua format")
    fmt_choice = Prompt.ask("Pilih format (1-4)", choices=["1", "2", "3", "4"], default="3")
    fmt_map = {
        "1": ["docx"],
        "2": ["md"],
        "3": ["html"],
        "4": ["md", "docx", "html"],
    }
    formats = fmt_map[fmt_choice]

    exporter = NovelExporter(project)
    with console.status(f"[bold cyan]📦 Mengompilasi naskah & ilustrasi ke: {', '.join(formats).upper()}...[/bold cyan]"):
        results = exporter.export_selected(formats, sync_public=False)
        public_dir = sync_project_to_public_downloads(project)

    illus_ch_count = len(project.list_illustrated_chapters())
    public_info = (
        f"📲 [bold yellow]Folder Download HP (Bisa dibuka di File Manager/Galeri):[/bold yellow]\n"
        f"   [bold green]{public_dir}[/bold green]\n\n"
        if public_dir
        else ""
    )

    labels = {"docx": "📘 File Word (DOCX)", "md": "📄 File Markdown (MD)", "html": "🌐 File HTML Reader"}
    file_lines = "".join(
        f"{labels[k]}: [dim]{results[k].name}[/dim]\n" for k in ("docx", "md", "html") if k in results
    )
    local_url = get_local_reader_url(results["html"]) if "html" in results else ""
    link_info = (
        f"🌐 [bold]Link Baca di Browser:[/bold]\n   [bold cyan]{local_url}[/bold cyan]\n\n" if local_url else ""
    )

    console.print(Panel(
        f"[bold green]✓ Novel berhasil diekspor![/bold green]\n\n"
        f"{link_info}"
        f"{public_info}"
        f"{file_lines}"
        f"[dim]Total bab yang diekspor: {len(drafted)} bab ({illus_ch_count} bab memiliki ilustrasi).[/dim]",
        title="🎉 Ekspor Berhasil",
        border_style="green",
    ))

    # Offer to open the first exported file (HTML preferred)
    open_target = results.get("html") or results.get("docx") or results.get("md")
    if open_target and Confirm.ask(f"[bold yellow]Buka {open_target.name} sekarang?[/bold yellow]", default=True):
        opened = open_file_in_viewer(open_target)
        console.print(f"[bold green]✓ Membuka:[/bold green] [bold cyan]{opened}[/bold cyan]")


def check_api_key_prompt(llm: LLMClient) -> None:
    """Ensure active provider API key is present (or keyless Grok Web / Ollama is active)."""
    if llm.provider == "grok_web":
        _show_grok_web_bridge_info()
        return
    if llm.provider == "ollama":
        return

    if not llm.api_key:
        if llm.provider == "grok":
            console.print(Panel(
                "[bold yellow]⚠️ xAI (Grok) API Key Belum Ditemukan![/bold yellow]\n\n"
                "• [bold green]Ingin Gratis Tanpa API Key?[/bold green] Ketik [bold green]web[/bold green] untuk langsung memakai [bold]xAI Grok Web (grok.com)[/bold]!\n"
                "• Atau masukkan xAI API Key dari: [cyan]https://console.x.ai[/cyan]\n"
                "• [dim]Ketik 'openrouter' untuk Hermes 4/3, atau 'gemini' untuk Google Gemini.[/dim]",
                title="🔑 Konfigurasi AI Engine (Grok)",
                border_style="yellow",
            ))
            key = Prompt.ask("[bold cyan]Ketik 'web' (Gratis via grok.com) atau masukkan xAI API Key[/bold cyan]", default="web")
            choice = key.strip().lower()
            if choice in ("web", "grok_web"):
                new_model = config.get_active_model("grok_web")
                config.save_settings(provider="grok_web", api_key="", model=new_model)
                llm.set_provider("grok_web", api_key="", model=new_model)
                console.print(f"[bold green]✓ Beralih ke xAI Grok Web (Gratis / Tanpa API Key)! ({new_model})[/bold green]\n")
                _show_grok_web_bridge_info()
                return
            elif choice in ("openrouter", "gemini"):
                llm.set_provider(choice)
                alt_key = config.get_api_key(choice)
                config.save_settings(provider=choice, api_key=alt_key, model=llm.model)
                check_api_key_prompt(llm)
                return
            elif key.strip():
                config.save_settings(provider="grok", api_key=key.strip(), model=llm.model)
                llm.set_api_key(key.strip())
                console.print("[bold green]✓ xAI Grok API Key berhasil disimpan![/bold green]\n")
        elif llm.provider == "openrouter":
            console.print(Panel(
                "[bold yellow]⚠️ OpenRouter API Key Belum Ditemukan![/bold yellow]\n\n"
                "OpenRouter digunakan untuk menjalankan [bold green]nousresearch/hermes-4-405b[/bold green].\n"
                "Dapatkan OpenRouter API Key di: [cyan]https://openrouter.ai/keys[/cyan]\n\n"
                "[dim]💡 Ketik 'web' untuk beralih ke Grok Web Gratis Tanpa API Key, atau 'grok' / 'gemini'.[/dim]",
                title="🔑 Konfigurasi AI Engine (OpenRouter)",
                border_style="yellow",
            ))
            key = Prompt.ask("[bold cyan]Masukkan OpenRouter API Key (atau ketik 'web' untuk Grok Web Gratis)[/bold cyan]", default="")
            choice = key.strip().lower()
            if choice in ("web", "grok_web"):
                new_model = config.get_active_model("grok_web")
                config.save_settings(provider="grok_web", api_key="", model=new_model)
                llm.set_provider("grok_web", api_key="", model=new_model)
                _show_grok_web_bridge_info()
                return
            elif choice in ("grok", "gemini"):
                llm.set_provider(choice)
                alt_key = config.get_api_key(choice)
                config.save_settings(provider=choice, api_key=alt_key, model=llm.model)
                check_api_key_prompt(llm)
                return
            elif key.strip():
                config.save_settings(provider="openrouter", api_key=key.strip(), model=llm.model)
                llm.set_api_key(key.strip())
                console.print("[bold green]✓ OpenRouter API Key berhasil disimpan![/bold green]\n")
        else:
            console.print(Panel(
                "[bold yellow]⚠️ Google Gemini API Key Belum Ditemukan![/bold yellow]\n\n"
                "Dapatkan Gemini API Key gratis di: [cyan]https://aistudio.google.com/app/apikey[/cyan]\n"
                "[dim]💡 Ketik 'web' jika ingin memakai xAI Grok Web Gratis Tanpa API Key.[/dim]",
                title="🔑 Konfigurasi AI Engine (Gemini)",
                border_style="yellow",
            ))
            key = Prompt.ask("[bold cyan]Masukkan Gemini API Key Anda (atau ketik 'web' untuk Grok Web Gratis)[/bold cyan]", default="")
            if key.strip().lower() in ("web", "grok_web"):
                new_model = config.get_active_model("grok_web")
                config.save_settings(provider="grok_web", api_key="", model=new_model)
                llm.set_provider("grok_web", api_key="", model=new_model)
                _show_grok_web_bridge_info()
                return
            elif key.strip():
                config.save_settings(provider="gemini", api_key=key.strip(), model=llm.model)
                llm.set_api_key(key.strip())
                console.print("[bold green]✓ Gemini API Key berhasil disimpan![/bold green]\n")


def main() -> None:
    """Application main loop."""
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    print_banner()

    llm = LLMClient()
    check_api_key_prompt(llm)

    current_project: Optional[NovelProject] = None

    while True:
        # Display active AI engine
        prov_label = _get_provider_display_name(llm.provider)
        console.print(f"[bold blue]🤖 AI Engine:[/bold blue] [bold cyan]{prov_label}[/bold cyan] [dim]({llm.model})[/dim]")

        # Display current project status bar
        if current_project:
            title = current_project.metadata.get("title", "Tanpa Judul")
            drafted_count = len(current_project.list_drafted_chapters())
            illus_count = len(current_project.list_illustrated_chapters())
            total_target = current_project.metadata.get("target_chapters", 0)

            if not current_project.is_foundation_complete():
                missing = ", ".join(current_project.get_missing_foundation_components())
                status_desc = f"[bold yellow]⚠️ Belum Siap: {missing}[/bold yellow]"
            else:
                status_desc = (
                    f"[bold green]{drafted_count}/{total_target} bab ditulis[/bold green] | "
                    f"[bold magenta]{illus_count} bab berilustrasi[/bold magenta]"
                )

            console.print(
                f"[bold magenta]📍 Proyek Aktif:[/bold magenta] [bold white]{title}[/bold white] "
                f"({status_desc})"
            )
        else:
            console.print("[dim]Belum ada proyek aktif yang dipilih.[/dim]")

        console.print("\n[bold cyan]=== MENU UTAMA GHOSTWRITER ===[/bold cyan]")
        console.print("  [bold white]1.[/bold white] 🌟 Buat Proyek Novel Baru")
        console.print("  [bold white]2.[/bold white] 📂 Buka / Hapus Proyek Novel")
        console.print("  [bold green]3.[/bold green] 📋 [bold]Studio Cerita[/bold] (Premis → World / Karakter → Outline → Bab & Beat)")
        console.print("  [bold white]4.[/bold white] 🎨 Ilustrasi Bab")
        console.print("  [bold white]5.[/bold white] 📖 Baca Naskah Bab")
        console.print("  [bold white]6.[/bold white] 📦 Export Novel (.md / .docx / .html)")
        console.print("  [bold white]7.[/bold white] ⚙️ Pengaturan AI")
        console.print("  [bold cyan]0.[/bold cyan] 🚪 Keluar")

        try:
            choice = Prompt.ask(
                "\n[bold green]Pilih opsi (0-7)[/bold green] [dim](Ctrl+C di submenu untuk kembali)[/dim]",
                choices=["0", "1", "2", "3", "4", "5", "6", "7"],
                default="3" if current_project else "1",
            )
        except KeyboardInterrupt:
            console.print("\n[dim]Ketik '0' untuk keluar dari aplikasi.[/dim]")
            continue

        try:
            if choice == "1":
                try:
                    created = run_new_novel_wizard(llm)
                    if created is not None:
                        current_project = created
                        llm.bind_project(current_project)
                except KeyboardInterrupt:
                    raise
                except Exception as e:
                    console.print(f"[bold red]Terjadi kesalahan saat membuat novel:[/bold red] {e}")

            elif choice == "2":
                current_project = select_existing_project(llm, current_project)
                if current_project is not None:
                    llm.bind_project(current_project)

            elif choice == "3":
                if not current_project:
                    console.print("[yellow]Buka atau buat proyek novel terlebih dahulu (Opsi 1 atau 2).[/yellow]")
                else:
                    show_world_and_characters(current_project, llm)

            elif choice == "4":
                if not current_project:
                    console.print("[yellow]Buka atau buat proyek novel terlebih dahulu (Opsi 1 atau 2).[/yellow]")
                else:
                    try:
                        illustrate_chapter_flow(current_project, llm)
                    except KeyboardInterrupt:
                        raise
                    except Exception as e:
                        console.print(f"[bold red]Terjadi kesalahan saat mengelola ilustrasi bab:[/bold red] {e}")

            elif choice == "5":
                if not current_project:
                    console.print("[yellow]Buka atau buat proyek novel terlebih dahulu.[/yellow]")
                else:
                    view_chapter_flow(current_project)

            elif choice == "6":
                if not current_project:
                    console.print("[yellow]Buka atau buat proyek novel terlebih dahulu.[/yellow]")
                else:
                    try:
                        export_novel_flow(current_project)
                    except KeyboardInterrupt:
                        raise
                    except Exception as e:
                        console.print(f"[bold red]Terjadi kesalahan saat ekspor:[/bold red] {e}")

            elif choice == "7":
                manage_settings(llm)

            elif choice == "0":
                console.print("\n[bold cyan]Terima kasih telah menggunakan GhostWriter AI! Selamat berkarya.[/bold cyan] 🖋️\n")
                break
        except KeyboardInterrupt:
            console.print("\n[bold yellow]↩️ Aksi dibatalkan. Kembali ke Menu Utama.[/bold yellow]")

        console.print("\n" + "─" * 60 + "\n")


if __name__ == "__main__":
    main()
