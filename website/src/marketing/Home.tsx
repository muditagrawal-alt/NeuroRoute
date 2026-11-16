import Capabilities from "./Capabilities";
import Hero from "./Hero";
import { Adopt, Band, Checking, ConsoleShowcase, Guard, Problem, Proof, Providers, Wordmark } from "./HomeSections";
import Story from "./Story";
import TryLive from "./TryLive";

export default function Home() {
  return (
    <>
      <Hero />
      <Providers />
      <Problem />
      <Band />
      <Story />
      <Capabilities />
      <Checking />
      <Proof />
      <Guard />
      <ConsoleShowcase />
      <TryLive />
      <Adopt />
      <Wordmark />
    </>
  );
}
