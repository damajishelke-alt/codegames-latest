from __future__ import annotations

from bs4 import BeautifulSoup
from app.models.schemas import ParsedStory, AcceptanceCriterion
from app.services.ado_service import ADOService
from app.utils.ac_parser import decode_html, parse_acceptance_criteria


class StoryService:
    def __init__(self):
        self.ado = ADOService()

    @staticmethod
    def _clean_html_text(raw: str | None) -> str:
        decoded = decode_html(raw)
        if not decoded:
            return ""
        return BeautifulSoup(decoded, "html.parser").get_text(" ", strip=True)

    async def fetch_and_parse(self, project_name: str, us_id: str) -> ParsedStory:
        story = await self.ado.fetch_user_story(project_name=project_name, us_id=us_id)
        fields = story.get("fields", {})

        title = self._clean_html_text(fields.get("System.Title", ""))
        description = self._clean_html_text(fields.get("System.Description", ""))
        raw_ac = fields.get("Microsoft.VSTS.Common.AcceptanceCriteria", "")

        ac_items = parse_acceptance_criteria(raw_ac)
        criteria = [AcceptanceCriterion(number=item["number"], text=item["text"]) for item in ac_items]

        return ParsedStory(
            us_id=us_id,
            title=title,
            description=description,
            acceptance_criteria=criteria,
        )
