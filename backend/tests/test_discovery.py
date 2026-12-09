import httpx
import pytest

from app.discovery.arxiv import ArxivDiscovery, ProviderBusy, ProviderUnavailable

FEED = """
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:s="http://a9.com/-/spec/opensearch/1.1/"
      xmlns:a="http://arxiv.org/schemas/atom">
  <s:totalResults>8</s:totalResults>
  <entry>
    <id>http://arxiv.org/abs/1706.03762v7</id>
    <title>Attention Is    All You Need</title>
    <author><name>Ashish Vaswani</name></author>
    <published>2017-06-12T00:00:00Z</published>
    <a:doi>10.1234/EXAMPLE</a:doi>
  </entry>
  <entry><id>https://arxiv.org/abs/1706.03762v6</id><title>Duplicate</title></entry>
</feed>
"""


def test_search_normalizes_deduplicates_and_paginates():
    def respond(request):
        assert request.url.host == 'export.arxiv.org'
        assert request.url.params['search_query'] == 'all:"attention research"'
        assert request.url.params['start'] == '3'
        return httpx.Response(200, text=FEED)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = ArxivDiscovery(client)
        result = provider.search('attention "research"', 3, 2)
        assert result.next_cursor == 5
        assert len(result.records) == 1
        paper = result.records[0]
        assert (paper.identifier, paper.year, paper.doi) == ('1706.03762', 2017, '10.1234/example')
        assert paper.title == 'Attention Is All You Need'
        assert paper.authors == ['Ashish Vaswani']
        assert paper.access_status == 'metadata_only'
        with pytest.raises(ProviderBusy):
            provider.search('attention', 5, 2)


@pytest.mark.parametrize('status, payload, exception', [
    (429, '', ProviderBusy),
    (503, '', ProviderUnavailable),
    (200, 'not XML', ProviderUnavailable),
    (200, '<!DOCTYPE feed [<!ENTITY foo "bar">]><feed/>', ProviderUnavailable),
])
def test_provider_errors_are_classified(status, payload, exception):
    transport = httpx.MockTransport(lambda _: httpx.Response(status, text=payload))
    with httpx.Client(transport=transport) as client, pytest.raises(exception):
        ArxivDiscovery(client).search('attention', 0, 10)
