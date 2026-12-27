"""Optional online tests for the real LinkedIn job search.

Run them explicitly with:
    pytest --integration --no-cov tests/integration/test_linkedin_search.py
"""

import asyncio

import pytest

from app.clients.linkedin_html_client import LinkedInHtmlClient
from app.clients.linkedin_session import LinkedInSession, create_authenticated_http_client
from app.core.config import Settings
from app.schemas.jobs import SeniorityLevel, WorkplaceType
from app.services.job_search import JobSearchService

pytestmark = pytest.mark.integration


def test_linkedin_search_integration(linkedin_settings: Settings) -> None:
    """Queries real jobs and validates the essential integrated response contract."""

    async def search() -> None:
        async with create_authenticated_http_client(linkedin_settings) as http_client:
            response = await JobSearchService(
                LinkedInHtmlClient(LinkedInSession(http_client, linkedin_settings))
            ).search(
                keywords="software engineer",
                geo_id="90009574",
                f_tpr="r2592000",
                start=0,
            )

        job_ids = [job.id for job in response.jobs]
        assert response.query.keywords == "software engineer"
        assert response.query.company_id is None
        assert response.query.geo_id == "90009574"
        assert response.query.f_tpr == "r2592000"
        assert response.pagination.count == len(response.jobs)
        assert response.jobs, "The online search returned no jobs."
        assert len(job_ids) == len(set(job_ids)), "The response contains duplicate job IDs."
        assert all(job.title or job.company or job.location for job in response.jobs)

    asyncio.run(search())


def test_linkedin_company_search_integration(linkedin_settings: Settings) -> None:
    """Queries Pfizer jobs by company ID without sending a user keyword."""

    async def search() -> None:
        async with create_authenticated_http_client(linkedin_settings) as http_client:
            response = await JobSearchService(
                LinkedInHtmlClient(LinkedInSession(http_client, linkedin_settings))
            ).search(
                keywords=None,
                geo_id="90009574",
                f_tpr="r2592000",
                start=0,
                company_id="1185",
            )

        job_ids = [job.id for job in response.jobs]
        assert response.query.keywords is None
        assert response.query.company_id == "1185"
        assert response.pagination.count == len(response.jobs)
        assert response.jobs, "The company search returned no jobs."
        assert len(job_ids) == len(set(job_ids)), "The search contains duplicate job IDs."
        assert all(job.company and "pfizer" in job.company.casefold() for job in response.jobs)

    asyncio.run(search())


@pytest.mark.parametrize(
    ("workplace_type", "labels"),
    [
        (["on_site"], ("(Presencial)",)),
        (["hybrid"], ("(Híbrido)",)),
        (["remote"], ("(Remoto)",)),
        (["on_site", "hybrid"], ("(Presencial)", "(Híbrido)")),
    ],
)
def test_linkedin_workplace_type_integration(
    linkedin_settings: Settings,
    workplace_type: list[WorkplaceType],
    labels: tuple[str, ...],
) -> None:
    """Checks that LinkedIn applies the filter, since it ignores unknown ones silently.

    Some cards declare no workplace type, and LinkedIn may include an occasional different one.
    """

    async def search() -> None:
        async with create_authenticated_http_client(linkedin_settings) as http_client:
            response = await JobSearchService(
                LinkedInHtmlClient(LinkedInSession(http_client, linkedin_settings))
            ).search(
                keywords="biomedicina",
                geo_id="90009574",
                f_tpr="r604800",
                start=0,
                workplace_type=workplace_type,
            )

        declared = [
            job.location
            for job in response.jobs
            if job.location and job.location.endswith(("(Presencial)", "(Híbrido)", "(Remoto)"))
        ]
        matching = [location for location in declared if location.endswith(labels)]
        assert declared, "No job card declares a workplace type."
        assert len(matching) / len(declared) >= 0.8

    asyncio.run(search())


def test_linkedin_seniority_and_workplace_integration(linkedin_settings: Settings) -> None:
    """Checks that LinkedIn applies both filters, since a wrong format silently drops one."""

    async def search_ids(
        workplace_type: list[WorkplaceType] | None,
        seniority_level: list[SeniorityLevel] | None,
    ) -> tuple[list[str], list[str]]:
        async with create_authenticated_http_client(linkedin_settings) as http_client:
            response = await JobSearchService(
                LinkedInHtmlClient(LinkedInSession(http_client, linkedin_settings))
            ).search(
                keywords="biomedicina",
                geo_id="90009574",
                f_tpr="r604800",
                start=0,
                workplace_type=workplace_type,
                seniority_level=seniority_level,
            )
        return [job.id for job in response.jobs], [job.location or "" for job in response.jobs]

    async def search() -> None:
        remote_ids, _ = await search_ids(["remote"], None)
        combined_ids, locations = await search_ids(["remote"], ["senior"])

        remote_count = sum(location.endswith("(Remoto)") for location in locations)
        assert remote_count / len(locations) >= 0.8, "The workplace type was not applied."
        assert combined_ids != remote_ids, "The seniority level was not applied."

    asyncio.run(search())
