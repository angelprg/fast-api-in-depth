import pytest
from httpx2 import AsyncClient

pytestmark = pytest.mark.usefixtures("everybody_is_staff")


@pytest.mark.xfail(strict=True, reason="The last one wins. Step 51 fixes this.")
async def test_nobody_overwrites_changes_they_have_not_seen(
    client: AsyncClient,
) -> None:
    shirt = {"name": "Shirt", "slug": "shirt", "description": "A shirt."}
    url = f"/products/{(await client.post('/products', json=shirt)).json()['id']}"

    # Two members of the staff open the same page.
    seen_by_ana = (await client.get(url)).json()["description"]
    seen_by_ben = (await client.get(url)).json()["description"]
    # Each adds a sentence to the text they see, and saves it.
    await client.patch(url, json={"description": f"{seen_by_ana} Made of cotton."})
    await client.patch(url, json={"description": f"{seen_by_ben} Washable."})

    text = (await client.get(url)).json()["description"]
    assert "Made of cotton." in text
