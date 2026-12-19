import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
CAPACITY_SCRIPT = REPOSITORY_ROOT / ".github/scripts/check_vps_capacity.sh"
RETENTION_SCRIPT = REPOSITORY_ROOT / ".github/scripts/retain_codrut_images.sh"
CAPTURE_ROLLBACK_SCRIPT = (
    REPOSITORY_ROOT / ".github/scripts/capture_codrut_rollback.sh"
)


def _write_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


class DeploySafeguardTests(unittest.TestCase):
    def _run_capacity(
        self,
        *,
        available_kib: int,
        used_percent: int,
        args: tuple[str, ...],
    ) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as temp_dir:
            binary_dir = Path(temp_dir)
            _write_executable(
                binary_dir / "df",
                "#!/bin/sh\n"
                "printf '%s\\n' "
                "'Filesystem 1024-blocks Used Available Capacity Mounted on' "
                f"'mock 100000000 1 {available_kib} {used_percent}% /'\n",
            )
            environment = {
                **os.environ,
                "PATH": f"{binary_dir}:{os.environ['PATH']}",
            }
            return subprocess.run(
                [str(CAPACITY_SCRIPT), *args],
                check=False,
                capture_output=True,
                text=True,
                env=environment,
            )

    def test_preflight_rejects_excess_usage_before_pull(self) -> None:
        result = self._run_capacity(
            available_kib=20 * 1024 * 1024,
            used_percent=86,
            args=("preflight", "/", "85", "8"),
        )

        self.assertEqual(result.returncode, 1)
        self.assertIn("exceeds 85%", result.stderr)

    def test_preflight_rejects_less_than_eight_gib_free(self) -> None:
        result = self._run_capacity(
            available_kib=(8 * 1024 * 1024) - 1,
            used_percent=50,
            args=("preflight", "/", "85", "8"),
        )

        self.assertEqual(result.returncode, 1)
        self.assertIn("below 8GiB", result.stderr)

    def test_scheduled_capacity_warns_at_eighty_and_fails_at_ninety(self) -> None:
        warning = self._run_capacity(
            available_kib=12 * 1024 * 1024,
            used_percent=80,
            args=("scheduled", "/", "80", "90"),
        )
        failure = self._run_capacity(
            available_kib=4 * 1024 * 1024,
            used_percent=90,
            args=("scheduled", "/", "80", "90"),
        )

        self.assertEqual(warning.returncode, 0)
        self.assertIn("CAPACITY_STATUS=warning", warning.stdout)
        self.assertEqual(failure.returncode, 1)
        self.assertIn("CAPACITY_STATUS=failure", failure.stdout)

    def test_capacity_schedule_dispatches_an_environment_bound_prod_run(self) -> None:
        capacity_workflow = (
            REPOSITORY_ROOT / ".github/workflows/vps-capacity-check.yml"
        ).read_text(encoding="utf-8")
        dispatch_job = capacity_workflow[
            capacity_workflow.index("  dispatch-production-check:")
            : capacity_workflow.index("  validate-production-ref:")
        ]
        validation_job = capacity_workflow[
            capacity_workflow.index("  validate-production-ref:")
            : capacity_workflow.index("  capacity:")
        ]
        capacity_job = capacity_workflow[capacity_workflow.index("  capacity:") :]

        self.assertIn("if: github.event_name == 'schedule'", dispatch_job)
        self.assertIn("actions: write", dispatch_job)
        self.assertIn("--ref prod", dispatch_job)
        self.assertNotIn("environment:", dispatch_job)
        self.assertIn(
            "if: github.event_name == 'workflow_dispatch'",
            validation_job,
        )
        self.assertIn('refs/heads/prod', validation_job)
        self.assertIn("needs: validate-production-ref", capacity_job)
        self.assertIn("environment: prod", capacity_job)
        self.assertNotIn("environment: production", capacity_job)

    def test_production_deploy_requires_and_injects_protected_result_guidance(self) -> None:
        preflight = (
            REPOSITORY_ROOT / ".github/workflows/_deploy-preflight.yml"
        ).read_text(encoding="utf-8")
        deploy = (
            REPOSITORY_ROOT / ".github/workflows/_deploy-vps.yml"
        ).read_text(encoding="utf-8")

        for workflow in (preflight, deploy):
            self.assertIn(
                "CODRUT_PROTECTED_RESULT_GUIDANCE_B64: "
                "${{ secrets.CODRUT_PROTECTED_RESULT_GUIDANCE_B64 }}",
                workflow,
            )
            self.assertGreaterEqual(
                workflow.count("CODRUT_PROTECTED_RESULT_GUIDANCE_B64"),
                2,
            )
        self.assertIn(
            "CODRUT_PROTECTED_RESULT_GUIDANCE_B64=$CODRUT_PROTECTED_RESULT_GUIDANCE_B64",
            deploy,
        )

    def test_retention_removes_only_obsolete_codrut_tags(self) -> None:
        current_backend = (
            "ghcr.io/trip-development/codrut-platform-backend:sha-current"
        )
        previous_backend = (
            "ghcr.io/trip-development/codrut-platform-backend:sha-previous"
        )
        current_frontend = (
            "ghcr.io/trip-development/codrut-platform-frontend:sha-current"
        )
        previous_frontend = (
            "ghcr.io/trip-development/codrut-platform-frontend:sha-previous"
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            docker_log = temp_path / "docker.log"
            _write_executable(
                temp_path / "docker",
                "#!/bin/sh\n"
                "printf 'call %s\\n' \"$*\" >> \"$DOCKER_LOG\"\n"
                "case \"$1:$2\" in\n"
                "  image:inspect) exit 0 ;;\n"
                "  image:ls)\n"
                "    printf '%s\\n' \\\n"
                f"      '{current_backend}' \\\n"
                f"      '{previous_backend}' \\\n"
                "      'ghcr.io/trip-development/codrut-platform-backend:sha-old' \\\n"
                f"      '{current_frontend}' \\\n"
                f"      '{previous_frontend}' \\\n"
                "      'ghcr.io/trip-development/codrut-platform-frontend:sha-old' \\\n"
                "      'postgres:17-bookworm'\n"
                "    ;;\n"
                "  image:rm) printf 'rm %s\\n' \"$4\" >> \"$DOCKER_LOG\" ;;\n"
                "  image:prune) printf 'prune\\n' >> \"$DOCKER_LOG\" ;;\n"
                "  *) exit 64 ;;\n"
                "esac\n",
            )
            result = subprocess.run(
                [
                    str(RETENTION_SCRIPT),
                    current_backend,
                    previous_backend,
                    current_frontend,
                    previous_frontend,
                ],
                check=False,
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "PATH": f"{temp_path}:{os.environ['PATH']}",
                    "DOCKER_LOG": str(docker_log),
                },
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            actions = docker_log.read_text(encoding="utf-8")
            self.assertIn("codrut-platform-backend:sha-old", actions)
            self.assertIn("codrut-platform-frontend:sha-old", actions)
            self.assertNotIn("postgres:17-bookworm", actions)
            self.assertNotIn(f"rm {current_backend}", actions)
            self.assertNotIn(f"rm {previous_backend}", actions)
            self.assertIn("prune", actions)

    def test_retention_refuses_non_codrut_repository(self) -> None:
        result = subprocess.run(
            [
                str(RETENTION_SCRIPT),
                "ghcr.io/example/unrelated:current",
                "ghcr.io/example/unrelated:previous",
                "ghcr.io/example/codrut-platform-frontend:current",
                "ghcr.io/example/codrut-platform-frontend:previous",
            ],
            check=False,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 1)
        self.assertIn("outside the Codrut backend repository", result.stderr)

    def test_rollback_capture_uses_live_refs_and_preserves_environment(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            (temp_path / ".env").write_text(
                "COMPOSE_PROJECT_NAME=codrut-platform\n"
                "BACKEND_IMAGE=stale-backend\n"
                "FRONTEND_IMAGE=stale-frontend\n"
                "CODRUT_SESSION_SECRET=preserved-secret\n",
                encoding="utf-8",
            )
            _write_executable(
                temp_path / "docker",
                "#!/bin/sh\n"
                "case \"$1:$2\" in\n"
                "  ps:-a)\n"
                "    case \"$*\" in\n"
                "      *service=backend*) printf 'backend-id\\n' ;;\n"
                "      *service=worker*) printf 'worker-id\\n' ;;\n"
                "      *service=frontend*) printf 'frontend-id\\n' ;;\n"
                "    esac\n"
                "    ;;\n"
                "  inspect:--format)\n"
                "    for argument in \"$@\"; do last=\"$argument\"; done\n"
                "    case \"$last\" in\n"
                "      backend-id|worker-id) printf 'backend:sha-live\\n' ;;\n"
                "      frontend-id) printf 'frontend:sha-live\\n' ;;\n"
                "    esac\n"
                "    ;;\n"
                "  image:inspect) exit 0 ;;\n"
                "  *) exit 64 ;;\n"
                "esac\n",
            )
            result = subprocess.run(
                [
                    str(CAPTURE_ROLLBACK_SCRIPT),
                    "previous-images.env",
                    ".env.rollback",
                ],
                check=False,
                capture_output=True,
                text=True,
                cwd=temp_path,
                env={
                    **os.environ,
                    "PATH": f"{temp_path}:{os.environ['PATH']}",
                },
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                (temp_path / "previous-images.env").read_text(encoding="utf-8"),
                "BACKEND_IMAGE=backend:sha-live\n"
                "FRONTEND_IMAGE=frontend:sha-live\n",
            )
            rollback_environment = (temp_path / ".env.rollback").read_text(
                encoding="utf-8"
            )
            self.assertIn("BACKEND_IMAGE=backend:sha-live", rollback_environment)
            self.assertIn("FRONTEND_IMAGE=frontend:sha-live", rollback_environment)
            self.assertIn(
                "CODRUT_SESSION_SECRET=preserved-secret", rollback_environment
            )
            self.assertEqual(
                stat.S_IMODE((temp_path / ".env.rollback").stat().st_mode),
                0o600,
            )

    def test_retention_occurs_only_after_public_readiness(self) -> None:
        workflow = (
            REPOSITORY_ROOT / ".github/workflows/_deploy-vps.yml"
        ).read_text(encoding="utf-8")

        self.assertLess(
            workflow.index("check_vps_capacity.sh preflight"),
            workflow.index("\"docker pull '${BACKEND_IMAGE}'"),
        )
        self.assertLess(
            workflow.index("Public health check passed"),
            workflow.index("bash ./retain_codrut_images.sh"),
        )
        self.assertNotIn("docker system prune", workflow)

    def test_candidate_images_and_environment_are_staged_before_cutover(self) -> None:
        workflow = (
            REPOSITORY_ROOT / ".github/workflows/_deploy-vps.yml"
        ).read_text(encoding="utf-8")

        backend_pull = workflow.index("\"docker pull '${BACKEND_IMAGE}'")
        next_environment = workflow.index("${DEPLOY_DIR}/.env.next")
        cutover = workflow.index("mv .env.next .env")
        restart = workflow.index("--wait backend worker frontend")

        self.assertLess(backend_pull, next_environment)
        self.assertLess(next_environment, cutover)
        self.assertLess(cutover, restart)
        self.assertNotIn("${DEPLOY_DIR}/.env\"", workflow)

    def test_rollback_refs_come_from_running_containers(self) -> None:
        workflow = (
            REPOSITORY_ROOT / ".github/workflows/_deploy-vps.yml"
        ).read_text(encoding="utf-8")
        capture_script = (
            REPOSITORY_ROOT / ".github/scripts/capture_codrut_rollback.sh"
        ).read_text(encoding="utf-8")

        self.assertLess(
            workflow.index(
                "capture_codrut_rollback.sh previous-images.env .env.rollback"
            ),
            workflow.index("${DEPLOY_DIR}/.env.next"),
        )
        self.assertIn("docker inspect --format '{{.Config.Image}}'", capture_script)
        self.assertIn("com.docker.compose.service=", capture_script)
        self.assertNotIn("BACKEND_IMAGE\" { print", capture_script)
        self.assertIn("docker ps -a", capture_script)
        self.assertIn("rollback_environment_path", capture_script)
        self.assertIn("Cannot capture rollback environment", capture_script)

    def test_public_readiness_follows_a_separate_release_ref_assertion(self) -> None:
        workflow = (
            REPOSITORY_ROOT / ".github/workflows/_deploy-vps.yml"
        ).read_text(encoding="utf-8")

        self.assertLess(
            workflow.index("bash ./assert_codrut_release.sh"),
            workflow.index('HEALTH_URL="${CODRUT_PUBLIC_APP_URL%/}'),
        )

    def test_ssh_compose_exec_calls_cannot_consume_the_deploy_heredoc(self) -> None:
        workflow = (
            REPOSITORY_ROOT / ".github/workflows/_deploy-vps.yml"
        ).read_text(encoding="utf-8")

        self.assertIn(
            "'psql -At -U \"$POSTGRES_USER\" -d \"$POSTGRES_DB\" "
            '-c "select version_num from alembic_version"\' \\\n'
            "              </dev/null",
            workflow,
        )
        self.assertIn(
            "assert hasattr(EmailSuppression, 'email_fingerprint')\" \\\n"
            "              </dev/null",
            workflow,
        )
        self.assertIn(
            "urllib.request.urlopen('http://127.0.0.1:8000/api/health/ready', "
            'timeout=10).read()" \\\n'
            "            </dev/null",
            workflow,
        )

    def test_retention_warns_without_invalidating_a_healthy_deploy(self) -> None:
        workflow = (
            REPOSITORY_ROOT / ".github/workflows/_deploy-vps.yml"
        ).read_text(encoding="utf-8")

        self.assertIn("if ! bash ./retain_codrut_images.sh", workflow)
        self.assertIn(
            "deployment is healthy, but image retention needs manual cleanup",
            workflow,
        )

    def test_deploy_verifies_active_log_rotation_for_every_service(self) -> None:
        workflow = (
            REPOSITORY_ROOT / ".github/workflows/_deploy-vps.yml"
        ).read_text(encoding="utf-8")

        self.assertIn("assert_bounded_log_config()", workflow)
        self.assertIn(
            "for service in traefik frontend backend worker db redis",
            workflow,
        )
        self.assertIn('"$max_size" != "10m"', workflow)
        self.assertIn('"$max_file" != "5"', workflow)

    def test_privacy_bridge_requires_fingerprint_aware_expand_release(self) -> None:
        workflow = (
            REPOSITORY_ROOT / ".github/workflows/_deploy-vps.yml"
        ).read_text(encoding="utf-8")

        guard = workflow.index("pre_migration_revision=")
        migrate = workflow.index('backend alembic upgrade head')
        self.assertLess(guard, migrate)
        self.assertIn("deploy the 0052 expand release first", workflow)
        self.assertIn("hasattr(EmailSuppression, 'email_fingerprint')", workflow)

    def test_prod_requires_explicit_legacy_campaign_owner(self) -> None:
        workflow = (
            REPOSITORY_ROOT / ".github/workflows/_deploy-vps.yml"
        ).read_text(encoding="utf-8")

        self.assertIn(
            "CODRUT_LEGACY_CAMPAIGN_CONTACT_OWNER_ID: "
            "${{ vars.CODRUT_LEGACY_CAMPAIGN_CONTACT_OWNER_ID }}",
            workflow,
        )
        self.assertIn(
            'if [[ "${DEPLOY_ENVIRONMENT}" == "prod" ]]; then\n'
            "            required_vars+=(CODRUT_LEGACY_CAMPAIGN_CONTACT_OWNER_ID)",
            workflow,
        )
        self.assertIn(
            "CODRUT_LEGACY_CAMPAIGN_CONTACT_OWNER_ID="
            "$CODRUT_LEGACY_CAMPAIGN_CONTACT_OWNER_ID",
            workflow,
        )

    def test_self_guarding_deploy_order(self) -> None:
        workflow = (
            REPOSITORY_ROOT / ".github/workflows/_deploy-vps.yml"
        ).read_text(encoding="utf-8")

        db_gate = workflow.index("bash ./codrut_db_gate.sh")
        compose_copied = workflow.index("            compose.yaml \\\n")
        compose_config = workflow.index('"${compose[@]}" config')
        backup = workflow.index("bash ./codrut_backup_before_deploy.sh")
        witnesses_before = workflow.index("bash ./codrut_capture_witnesses.sh inainte")
        migrate = workflow.index("backend alembic upgrade head")
        cutover = workflow.index("mv .env.next .env")
        verify = workflow.index("bash ./codrut_verify_after_deploy.sh")
        retention = workflow.index("bash ./retain_codrut_images.sh")

        self.assertLess(db_gate, compose_copied)
        self.assertLess(compose_copied, compose_config)
        self.assertLess(workflow.index("check_vps_capacity.sh preflight"), backup)
        self.assertLess(backup, migrate)
        self.assertLess(witnesses_before, cutover)
        self.assertLess(workflow.index('>"${STARE}/BAZA_ATINSA"'), migrate)
        self.assertLess(cutover, workflow.index('>"${STARE}/CUTOVER"'))
        self.assertLess(verify, retention)
        self.assertNotIn("logs --tail", workflow)
        self.assertIn("REZULTAT:", workflow)

    def test_rollback_runs_only_on_a_read_rollback_decision(self) -> None:
        workflow = (
            REPOSITORY_ROOT / ".github/workflows/_deploy-vps.yml"
        ).read_text(encoding="utf-8")

        self.assertEqual(workflow.count("bash ./codrut_auto_rollback.sh"), 1)
        rollback_step = workflow[
            workflow.index("      - name: Automatic rollback")
            : workflow.index("      - name: Retain images after a verified deploy")
        ]
        self.assertIn(
            "if: always() && steps.verificare.outputs.decizie == 'INTOARCERE'",
            rollback_step,
        )
        self.assertIn("bash ./codrut_auto_rollback.sh", rollback_step)
        retention_step = workflow[
            workflow.index("      - name: Retain images after a verified deploy")
            : workflow.index("      - name: Deploy result")
        ]
        # plicul 310 (obs. 8): pastrarea numai dupa hotararea URCAT, nu dupa verificare
        self.assertIn(
            "if: always() && steps.hotarare.outputs.pastrare == 'DA'",
            retention_step,
        )
        self.assertNotIn("steps.verificare.outputs.decizie", retention_step)


if __name__ == "__main__":
    unittest.main()
